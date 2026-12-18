// Shared staggered stiff-string finite differences and reciprocal ports.
#include "bowed.c"

#define ZN 21
#define ZM 56
#define ZF 30
#define ZU 9
#define ZT 14

typedef struct {
    String right, left;
    double x, y, right_t, left_t, base, EA, slip, dx, vx, z, resistance, load;
    Port fret[ZF];
} Course;

typedef struct {
    int n, sub, guzheng;
    double rail, h, spacing, pick, slip_gain, frets[ZF][2];
    double m[ZM][3+ZN], q[ZM], v[ZM], last;
    Course string[ZN];
} Zither;

size_t zither_bytes(void) {return sizeof(Zither);}

static int line(String *r, double L, double h, const double *p, int maxn, int back) {
    r->mu=p[2]; r->r=p[3]; r->T=p[4]; r->EI=p[5]; r->EA=p[6];
    // Use a fixed mesh for every time-refinement run of a given kind.
    double grid_rate=maxn>100 ? 96000. : FS;
    double c=r->T/r->mu/sq(grid_rate), B=r->EI/r->mu/sq(grid_rate);
    int n=(int)(.78*L/sqrt(.5*(c+sqrt(c*c+16*B))));
    if (n>maxn) n=maxn;
    if (n<5 || n>GRID-3) return 1;
    Line *l=&r->y;
    l->dx=L/n; l->n=n;
    l->step_mass=h/(r->mu*l->dx);
    l->bend=r->EI/(l->dx*l->dx*l->dx);
    l->damping=2.*h*(back ? 3.2 : .78);
    l->viscosity=2.*h*(back ? .006 : .0023)/(l->dx*l->dx);
    r->z=*l;
    return 0;
}

int zither_init(Zither *s, const double *cfg, const double *p, const double *m, const double *frets) {
    memset(s,0,sizeof(*s));
    s->n=(int)cfg[0]; s->rail=cfg[1]; s->sub=(int)cfg[2];
    s->h=1./(s->sub*FS);
    s->pick=cfg[3]; s->slip_gain=cfg[4]; s->spacing=cfg[5];
    s->guzheng=(s->n==21);
    memcpy(s->m,m,sizeof(s->m));
    memcpy(s->frets,frets,sizeof(s->frets));
    for (int j=0; j<s->n; ++j,p+=7) {
        Course *w=&s->string[j];
        w->x=p[0]; w->y=p[1]; w->base=p[4]; w->EA=p[6];
        if (line(&w->right,w->x,s->h,p,s->guzheng ? 52 : (s->sub==1 ? 98 : 220),0)) return 1;
        if (s->guzheng) {
            if (line(&w->left,s->rail-w->x,s->h,p,44,1)) return 1;
        } else {
            for (int k=0; k<ZF; ++k) w->fret[k]=port(&w->right.z,s->frets[k][0],0.);
        }
    }
    return 0;
}

// The rounded nail has a prescribed centre. Pressure and tangential forces
// follow the local gap and relative velocity, including the effect of the
// unknown current impulse through the point mobility.
static double nail(const Zither *s, Course *w, const double *a, double vy, double vz,
                   double *reaction, double dt) {
    if (a[3]<=0. || fabs(a[1]-w->y)>.035 || a[0]<=0.) return 0.;
    double x=s->guzheng ? w->x-a[0] : a[0];
    if (x<=0. || x>=w->x) return 0.;
    String *r=&w->right;
    Port p=port(&r->y,x,.0018);
    double cy=w->y+at(r->y.q,p)-a[1], cz=at(r->z.q,p)+a[2];
    double rad=a[3]+r->r, d2=cy*cy+cz*cz;
    if (d2>=sq(rad)) return 0.;
    double d=sqrt(d2);
    double ny=d<1.e-9 ? 0. : cy/d, nz=d<1.e-9 ? 1. : cz/d;
    double ry=vy-at(r->y.v,p), rz=vz-at(r->z.v,p);
    double Y=compliance(&r->y,p), k=s->pick;
    double damp=.37+k*s->h;
    double F=fmax(0.,(k*(rad-d)+damp*(ny*ry+nz*rz))/(1.+damp*Y));
    double tangential=clip((nz*ry-ny*rz)/(Y+.09),.32*F);
    double fy=ny*F+nz*tangential, fz=nz*F-ny*tangential;
    push(&r->y,p,fy); push(&r->z,p,fz);
    reaction[0]-=dt*fy;
    reaction[1]+=dt*fz;
    return F;
}

static double finger_load(Zither *s, Course *w, const double *a, double *reaction, double dt) {
    double dy=a[5]-w->y;
    if (fabs(dy)>=.5*s->spacing || a[6]<=0.) return 0.;
    double x=s->guzheng ? a[4]-w->x : a[4];
    if (x<=0. || x>=(s->guzheng ? s->rail-w->x : w->x)) return 0.;
    String *r=s->guzheng ? &w->left : &w->right;
    Port p=port(&r->y,x,.005);
    double force=a[6]*(1.-sq(2.*dy/s->spacing));
    double Y=.5*compliance(&r->z,p);
    double fy=clip(a[7],.95*force);
    // Dissipation at the fingertip is bounded by the current load.
    double damping=.8*force;
    double fz=fmax(0.,(force-damping*mid(&r->z,p))/(1.+Y*damping));
    double ty=clip((fy-.35*damping*mid(&r->y,p))/(1.+.35*damping*Y),.97*force);
    push(&r->z,p,fz); push(&r->y,p,ty);
    reaction[2]-=dt*ty; reaction[3]+=dt*fz;
    return fz;
}

static void high_frets(const Zither *s, Course *w, double *row, double dt) {
    String *r=&w->right;
    const double k=3.2e5;
    for (int j=0; j<ZF; ++j) {
        Port p=w->fret[j];
        double d=at(r->z.q,p)-s->frets[j][1];
        double v=at(r->z.v,p);
        if (d+s->h*v<=0.) continue;
        double Y=compliance(&r->z,p), C=.48+k*s->h;
        double f=fmax(0.,(k*d+C*v)/(1.+C*Y));
        if (f>0.) {
            push(&r->z,p,-f);
            double friction=clip(-mid(&r->y,p)/(.5*Y+.0025),.16*f);
            push(&r->y,p,friction);
            row[9]+=f*dt;
            row[10]=j+1;
        }
    }
}

// The two spans have separate extension and tension. A material transfer
// variable increases available right-span length, reducing the tension
// imbalance. The post also has a finite horizontal mass and restoring force.
static void tensions(Zither *s, Course *w) {
    double K=w->EA/w->x, u=extension(&w->right);
    double alpha=s->guzheng ? .010/w->x : .065;
    w->right_t=w->base+K*(u+w->dx-w->slip-alpha*w->z);
    if (s->guzheng) {
        double length=s->rail-w->x, H=w->EA/length, beta=.016/length;
        w->left_t=w->base+H*(extension(&w->left)-w->dx+w->slip-beta*w->z);
        double diff=w->right_t-w->left_t;
        double limit=.095*w->base*(alpha+beta);
        double transfer=(diff-clip(diff,limit))/(K+H);
        double slide=s->slip_gain*s->h*410.;
        double dl=slide/(1.+slide)*transfer;
        w->slip+=dl;
        w->right_t-=K*dl;
        w->left_t+=H*dl;
        w->vx+=s->h*(w->left_t-w->right_t-48000.*w->dx-5.*w->vx)/.016;
        w->dx+=s->h*w->vx;
        w->load=beta*(w->left_t-w->base);
    } else w->load=0.;
    w->load+=alpha*(w->right_t-w->base);
}

static inline double kick_span(String *r, double T) {
    // Small lateral rocking ratio at the notch. The displacement update
    // uses the transpose of the same projection.
    return kick(&r->z,T)+.16*kick(&r->y,T);
}

static inline void set_bridge(String *r, double z, double h) {
    r->z.v[0]=(z-r->z.q[0])/h;
    r->y.v[0]=.16*r->z.v[0];
    r->z.q[0]=z;
    r->y.q[0]=.16*z;
}

static double plate(Zither *s) {
    double rate=0., h=s->h;
    double disp[ZN]={0.};
    for (int i=0; i<ZM; ++i) {
        const double *m=s->m[i];
        double force=0.;
        for (int j=0; j<s->n; ++j) force+=m[3+j]*s->string[j].load;
        s->v[i]+=h*(force-sq(m[0])*s->q[i]-2.*m[1]*s->v[i]);
        s->q[i]+=h*s->v[i];
        rate+=m[2]*s->v[i];
        for (int j=0; j<s->n; ++j) disp[j]+=m[3+j]*s->q[i];
    }
    for (int j=0; j<s->n; ++j) {
        Course *w=&s->string[j];
        w->z=disp[j];
        set_bridge(&w->right,w->z,h);
        if (s->guzheng) set_bridge(&w->left,w->z,h);
    }
    double p=1.204/(4.*PI)*(rate-s->last)/h;
    s->last=rate;
    return p;
}

static inline void brake(String *r, double length, double load) {
    if (!load) return;
    Port p=port(&r->z,.19*length,.014);
    double Y=.5*compliance(&r->z,p)+.35/load;
    push(&r->z,p,-mid(&r->z,p)/Y);
    push(&r->y,p,-mid(&r->y,p)/Y);
}

static inline double energy(const String *r, double h, double T) {
    return mechanical(&r->y,h,T)+mechanical(&r->z,h,T);
}

int zither_run(Zither *s, int n, const double *u, double *audio, double *reaction, double *trace) {
    double dt=1./(20*s->sub);
    for (int tick=0; tick<n; ++tick,u+=ZU,reaction+=4,trace+=ZT*s->n) {
        double vy=(u[ZU+1]-u[1])*2400., vz=-(u[ZU+2]-u[2])*2400.;
        for (int frame=0; frame<20; ++frame) {
            double p=0.;
            for (int sub=0; sub<s->sub; ++sub) {
                double a[ZU], t=(frame*s->sub+sub+.5)*dt;
                for (int l=0;l<ZU;++l) a[l]=u[l]+t*(u[ZU+l]-u[l]);
                for (int j=0; j<s->n; ++j) {
                    Course *w=&s->string[j];
                    double *r=trace+j*ZT;
                    tensions(s,w);
                    if (!(w->right_t<1.55*w->base && w->right_t>.6*w->base) ||
                        (s->guzheng && !(w->left_t<1.55*w->base && w->left_t>.6*w->base)))
                        return tick+1;
                    w->load+=kick_span(&w->right,w->right_t);
                    if (s->guzheng) w->load+=kick_span(&w->left,w->left_t);
                    r[7]+=dt*nail(s,w,a,vy,vz,reaction,dt);
                    r[8]+=dt*finger_load(s,w,a,reaction,dt);
                    if (!s->guzheng) high_frets(s,w,r,dt);
                    brake(&w->right,w->x,a[8]);
                    drift(&w->right.y,s->h); drift(&w->right.z,s->h);
                    if (s->guzheng) {
                        drift(&w->left.y,s->h); drift(&w->left.z,s->h);
                    }
                    r[6]+=dt*w->load;
                }
                p+=plate(s);
            }
            *audio++=p/s->sub;
        }
        for (int j=0; j<s->n; ++j) {
            Course *w=&s->string[j];
            double *r=trace+j*ZT;
            int k=(int)((s->guzheng ? .41 : .091)*w->right.y.n);
            r[0]=w->right.z.q[k]; r[1]=w->right.y.q[k];
            r[2]=w->left.z.q[(int)(.39*w->left.z.n)];
            r[3]=w->right_t; r[4]=w->left_t; r[5]=w->z;
            r[11]=w->slip; r[12]=w->dx;
            r[13]=energy(&w->right,s->h,w->right_t);
            if (s->guzheng) r[13]+=energy(&w->left,s->h,w->left_t);
        }
    }
    return 0;
}

void zither_pose(const Zither *s, double *out) {
    for (int j=0; j<s->n; ++j)
        for (int side=0; side<2; ++side) {
            const String *r=side ? &s->string[j].left : &s->string[j].right;
            for (int k=0; k<=32; ++k) {
                double x=r->y.n*k/32.;
                int i=(int)x;
                double w=x-i;
                *out++=(1.-w)*r->y.q[i]+w*r->y.q[i+1];
                *out++=-(1.-w)*r->z.q[i]-w*r->z.q[i+1];
            }
        }
}
