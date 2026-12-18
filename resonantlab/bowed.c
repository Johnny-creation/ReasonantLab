// Four stiff strings. Internal coordinates: x bridge -> nut, y across bridge,
// z into the top, u = radius times twist. All C API buffers contain doubles.
#include <math.h>
#include <stddef.h>
#include <string.h>

#define M 128
#define GRID 256
#define PI 3.141592653589793
#define FS 48000.
#define NS 4
#define NC 17
#define NT 52

typedef struct {
    int n;
    double q[GRID], v[GRID], prev[GRID];
    double dx, step_mass, bend, damping, viscosity;
} Line;

typedef struct {
    Line y, z, twist;
    double mu, r, T, EI, EA, tension, torsion, angle;
    double hair, heat, board[GRID];
    int sliding;
} String;

typedef struct {
    String str[NS];
    double L, h, radius, height, width, loss;
    int cello, sub, thermal, fixed;
    double mode[M][9], v[M], q[M], body[6], volume_speed;
} State;

typedef struct {
    // A finite hair ribbon, sampled at its two Gauss points.
    int i, j;
    double a, b;
} Port;

size_t bow_bytes(void) { return sizeof(State); }

static int initialize_line(Line *l, double L, double h, double mu,
                           double tension, double EI, double decay, double visc) {
    // Fixed spatial mesh across refinement runs. Leave headroom for stretch.
    double c = tension/mu/(FS*FS), B = EI/mu/(FS*FS);
    l->n = (int)(.89*L/sqrt(.5*(c+sqrt(c*c+16*B))));
    if (l->n < 4 || l->n > GRID-3) return 1;
    l->dx = L/l->n;
    l->step_mass = h/(mu*l->dx);
    l->bend = EI/(l->dx*l->dx*l->dx);
    l->damping = 2.*decay*h;
    l->viscosity = 2.*visc*h/(l->dx*l->dx);
    return 0;
}

int bow_init(State *s, const double *cfg, const double *w, const double *modes) {
    memset(s, 0, sizeof(*s));
    s->L = cfg[0]; s->radius = cfg[2]; s->height = cfg[3];
    s->cello = (int)cfg[4]; s->sub = (int)cfg[5]; s->thermal = (int)cfg[6];
    s->fixed = (int)cfg[7]; s->loss = cfg[8] ? 0. : 1.;
    s->h = 1./(FS*s->sub);
    s->width = s->cello ? .010 : .008;
    memcpy(s->mode, modes, sizeof(s->mode));
    for (int j=0; j<NS; ++j, w+=5) {
        String *r = &s->str[j];
        r->mu=w[0]; r->r=w[1]; r->T=r->tension=w[2]; r->EI=w[3]; r->EA=w[4];
        r->angle = cfg[1]*(2*j-3)*PI/180.;
        double visc = s->loss*(s->cello ? .00165 : .00112);
        if (initialize_line(&r->y,s->L,s->h,r->mu,r->T,r->EI,s->loss*.85,visc))
            return 1;
        r->z = r->y;
        // Effective tangential torsional impedance and wave speed.
        double vel = 4.8*sqrt(r->T/r->mu), Z = 3.3*sqrt(r->mu*r->T);
        r->torsion = vel*Z;
        if (initialize_line(&r->twist,s->L,s->h,Z/vel,r->torsion,0.,s->loss*45.,visc))
            return 1;
        for (int i=1; i<r->y.n; ++i) {
            double x=1.-(double)i/r->y.n;
            r->board[i] = x > .81 ? 1. :
                (s->cello ? .0006 : .00032)+x*(s->cello ? .009 : .0054)*(1.-.11*j);
        }
    }
    return 0;
}

static inline double sq(double x) { return x*x; }
static inline double clip(double x, double limit) { return fmin(limit, fmax(x,-limit)); }

static inline Port port(const Line *l, double x, double width) {
    double u=x/l->dx, d=width*.2886751345948129/l->dx;
    double a=fmax(1.,fmin(u-d,l->n-1.000001));
    double b=fmax(1.,fmin(u+d,l->n-1.000001));
    int i=(int)a, j=(int)b;
    return (Port){i,j,a-i,b-j};
}

static inline double at(const double *a, Port p) {
    return .5*((1.-p.a)*a[p.i]+p.a*a[p.i+1]+(1.-p.b)*a[p.j]+p.b*a[p.j+1]);
}

static inline double compliance(const Line *l, Port p) {
    double d=sq(1.-p.a)+sq(p.a)+sq(1.-p.b)+sq(p.b);
    if (p.i==p.j) d+=2.*((1.-p.a)*(1.-p.b)+p.a*p.b);
    if (p.i+1==p.j) d+=2.*p.a*(1.-p.b);
    return .25*l->step_mass*d;
}

static inline void push(Line *l, Port p, double F) {
    double u=.5*l->step_mass*F;
    l->v[p.i]+=u*(1.-p.a); l->v[p.i+1]+=u*p.a;
    l->v[p.j]+=u*(1.-p.b); l->v[p.j+1]+=u*p.b;
}

static inline double mid(const Line *l, Port p) {
    return .5*(at(l->prev,p)+at(l->v,p));
}

// Simply supported ends. D2^T D2 gives the bending force, including
// boundary work. The body receives the derivative of the same potential.
static double kick(Line *l, double tension) {
    double *q=l->q, *v=l->v, *prev=l->prev;
    int n=l->n;
    memcpy(prev,v,(n+1)*sizeof(double));
    double t=tension/l->dx, b=l->bend;
    double end=t*(q[1]-q[0])-b*(q[0]-2*q[1]+q[2]);
    double d2[GRID];
    d2[0]=d2[n]=0.;
    for (int i=1; i<n; ++i) d2[i]=q[i-1]-2.*q[i]+q[i+1];
    for (int i=1; i<n; ++i)
        v[i]=(1.-l->damping)*prev[i]+l->viscosity*(prev[i-1]-2.*prev[i]+prev[i+1])
          +l->step_mass*(t*d2[i]-b*(d2[i-1]-2.*d2[i]+d2[i+1]));
    return end;
}

static inline void drift(Line *l, double h) {
    for (int i=1; i<l->n; ++i) l->q[i]+=h*l->v[i];
}

static inline double extension(String *r) {
    double d=0.;
    for (int i=0; i<r->y.n; ++i)
        d+=sq(r->y.q[i+1]-r->y.q[i])+sq(r->z.q[i+1]-r->z.q[i]);
    return d/(2.*r->y.dx);
}

// Discrete leapfrog energy of a linear line. q_new^T K q_old / 2
// avoids interpreting staggered samples as a synchronous energy drift.
static double mechanical(const Line *l, double h, double T) {
    double energy=0., m=h/l->step_mass;
    for (int i=0; i<l->n; ++i) {
        double dx=l->q[i+1]-l->q[i];
        energy+=T/l->dx*dx*(dx-h*(l->v[i+1]-l->v[i]));
        if (i) {
            double u=l->q[i-1]-2.*l->q[i]+l->q[i+1];
            double du=l->v[i-1]-2.*l->v[i]+l->v[i+1];
            energy+=m*sq(l->v[i])+l->bend*u*(u-h*du);
        }
    }
    return .5*energy;
}

// Material coordinate of the hair ribbon follows a Kelvin-Voigt element.
// Solve the velocity-weakening slip branch analytically, keeping static
// contact while its required force is inside the friction cone.
static double rosin(String *r, const State *s, Port p, Port u, double N,
                    double speed, double *stick, double *diss) {
    const double k=92000., drag=3.1;
    double h=s->h, Y=1./(drag+h*k);
    double gap=speed+k*r->hair*Y-mid(&r->y,p)-mid(&r->twist,u);
    double R=Y+.5*(compliance(&r->y,p)+compliance(&r->twist,u));
    double max_mu=1.09/(1.+.012*r->heat), min_mu=.195;
    double g=fabs(gap), slip=0., F=0.;
    if (N>0.) {
        // |gap| = slip + R*N*(mu_d + (mu_s-mu_d)/(1+slip/v0)).
        double v0=.062, a=g-R*N*min_mu;
        double disc=sq(a+v0)-4.*v0*R*N*(max_mu-min_mu);
        if ((r->sliding || g>R*N*max_mu) && disc>0.)
            slip=fmax(0.,.5*(a-v0+sqrt(disc)));
        F=copysign((g-slip)/R,gap);
        *stick=(slip==0.);
    }
    r->sliding=slip>0.;
    r->hair+=h*Y*(F-k*r->hair);
    push(&r->y,p,F); push(&r->twist,u,F);
    *diss=fabs(F)*slip*h;
    // Local heat capacity and cooling. Fresh hair advects through the patch.
    if (s->thermal) r->heat=fmin(85.,(r->heat+*diss/.00016)/
                                        (1.+h*(190.+fabs(speed)/.0013)));
    return F;
}

// Distribute a commanded normal load by solving sum k*[height-d]_+=N.
// A steeper tilt raises the treble side. Deflected strings can lose contact.
static void normal_load(const State *s, const Port *p, double tilt, double N, double *f) {
    if (N<=0.) return;
    const double k=s->cello ? 3150. : 2250.;
    double z[NS], d=0.;
    for (int j=0; j<NS; ++j) {
        const String *r=&s->str[j];
        z[j]=s->radius*cos(r->angle-tilt)-at(r->z.q,p[j]);
        d+=z[j];
    }
    d=(d-N/k)/NS;
    for (int pass=0; pass<NS; ++pass) {
        double sum=-N/k;
        int active=0;
        for (int j=0; j<NS; ++j)
            if (z[j]>d) { ++active; sum+=z[j]; }
        if (!active) return;
        double next=sum/active;
        if (fabs(next-d)<1.e-13) break;
        d=next;
    }
    for (int j=0; j<NS; ++j) f[j]=k*fmax(0.,z[j]-d);
}

static double finger(String *r, const State *s, double x, double load, double *work) {
    Port p={0};
    if (load>0. && x>0.) {
        p=port(&r->z,s->L-x,s->cello ? .007 : .004);
        push(&r->z,p,load);
        // Tangential stick limited by fingertip traction, without deleting
        // either half of the vibrating span when a finger is lifted.
        double lateral=clip(-2.*mid(&r->y,p)/compliance(&r->y,p),.85*load);
        push(&r->y,p,lateral);
        double damp=-mid(&r->z,p)/(1./(1.6*load)+.5*compliance(&r->z,p));
        push(&r->z,p,damp);
    }
    // Implicit one-sided penalty at every node over the fingerboard.
    double sum=0., k=s->cello ? 2.4e5 : 1.9e5, Y=.5*r->z.step_mass;
    for (int i=1; i<r->z.n; ++i) {
        double d=r->z.q[i]-r->board[i];
        double w=.5*(r->z.prev[i]+r->z.v[i]);
        if (d+s->h*w<=0.) continue;
        double c=k*s->h+2.0;
        double f=fmax(0.,(k*d+c*w)/(1.+c*Y));
        r->z.v[i]-=r->z.step_mass*f;
        sum+=f;
    }
    if (load>0. && x>0.) *work+=s->h*load*mid(&r->z,p);
    return sum;
}

static double advance_body(State *s, double y, double z, double mute, double *reaction) {
    if (s->fixed) return 0.;
    double h=s->h, free=0., Y=0.;
    for (int i=0; i<M; ++i) {
        double *b=s->mode[i], v=s->v[i];
        s->v[i]=v+h*(b[2]*y+b[3]*z-sq(b[0])*s->q[i]-2.*s->loss*b[1]*v);
        free+=.5*b[2]*(v+s->v[i]);
        Y+=.5*h*sq(b[2]);
    }
    *reaction=58.*mute*free/(1.+58.*mute*Y);
    double U=0.;
    memset(s->body,0,sizeof(s->body));
    for (int i=0; i<M; ++i) {
        double *b=s->mode[i];
        s->v[i]-=h*b[2]*(*reaction);
        s->q[i]+=h*s->v[i];
        U+=b[4]*s->v[i];
        s->body[0]+=b[2]*s->q[i]; s->body[1]+=b[3]*s->q[i];
        for (int j=2; j<6; ++j) s->body[j]+=b[j+3]*s->q[i];
    }
    double p=1.204/(4.*PI)*(U-s->volume_speed)/h;
    s->volume_speed=U;
    return p;
}

static int observe(State *s, double *out) {
    for (int j=0; j<NS; ++j) {
        String *r=&s->str[j];
        out[2+j]=r->y.q[(int)(.413*r->y.n)];
        out[18+j]=r->heat;
        out[26+j]=r->tension;
        out[30+j]=mechanical(&r->y,s->h,r->T)+mechanical(&r->z,s->h,r->T)
                 +mechanical(&r->twist,s->h,r->torsion)+.5*r->EA/s->L*sq(extension(r))
                 +.5*92000.*sq(r->hair);
        out[47+j]=r->z.q[(int)(.413*r->y.n)];
        if (!isfinite(out[30+j]) || out[30+j]>5.) return 1;
    }
    for (int i=0; i<M; ++i)
        out[34]+=.5*(sq(s->v[i])+sq(s->mode[i][0])*s->q[i]*(s->q[i]-s->h*s->v[i]));
    for (int j=0; j<6; ++j) out[35+j]=s->body[j];
    return 0;
}

int bow_run(State *s, int n, const double *ctrl, double *audio, double *bridge, double *out) {
    const int steps=20*s->sub;
    const double dt=1./steps;
    for (int tick=0; tick<n; ++tick, ctrl+=NC, out+=NT) {
        for (int frame=0; frame<20; ++frame) {
            double sum=0., signal=0.;
            for (int sub=0; sub<s->sub; ++sub) {
                double t=(frame*s->sub+sub+.5)*dt, a[NC], N[NS]={0.};
                for (int k=0; k<NC; ++k) a[k]=ctrl[k]+t*(ctrl[NC+k]-ctrl[k]);
                Port p[NS];
                for (int j=0; j<NS; ++j)
                    p[j]=port(&s->str[j].y,a[2],s->width);
                normal_load(s,p,a[3]*PI/180.,a[2]>s->width*.5 ? a[1] : 0.,N);
                double y=0., z=0.;
                for (int j=0; j<NS; ++j) {
                    String *r=&s->str[j];
                    r->tension=r->T+r->EA*extension(r)/s->L;
                    if (!(r->tension<1.35*r->T)) return tick+1;
                    double fy=kick(&r->y,r->tension);
                    double fz=kick(&r->z,r->tension);
                    kick(&r->twist,r->torsion);
                    y+=fy+(s->fixed ? 0. : fz*s->radius*sin(r->angle)/s->height);
                    z+=fz;
                    if (a[12+j]) {
                        Port pl=port(&r->y,s->L*.245,s->width);
                        push(&r->y,pl,a[12+j]);
                        out[45]+=s->h*a[12+j]*mid(&r->y,pl);
                    }
                    out[22+j]+=dt*finger(r,s,a[4+j],a[8+j],out+45);
                    push(&r->z,p[j],N[j]);
                    Port u=port(&r->twist,a[2],s->width);
                    double stick=0., dissipated=0.;
                    double F=rosin(r,s,p[j],u,N[j],a[0],&stick,&dissipated);
                    out[0]-=F*dt; out[1]+=N[j]*dt;
                    out[6+j]+=N[j]*dt; out[10+j]+=F*dt;
                    out[14+j]+=stick*dt;
                    out[41+j]+=dt*(mid(&r->y,p[j])+mid(&r->twist,u));
                    out[45]+=s->h*(F*a[0]+N[j]*mid(&r->z,p[j]));
                    out[46]+=dissipated;
                    drift(&r->y,s->h); drift(&r->z,s->h); drift(&r->twist,s->h);
                }
                double reaction=0.;
                signal+=advance_body(s,y,z,a[16],&reaction);
                out[51]+=dt*reaction;
                sum+=y;
                for (int j=0; j<NS; ++j) {
                    String *r=&s->str[j];
                    double end=s->body[1]+s->body[0]*s->radius*sin(r->angle)/s->height;
                    r->y.v[0]=(s->body[0]-r->y.q[0])/s->h;
                    r->z.v[0]=(end-r->z.q[0])/s->h;
                    r->y.q[0]=s->body[0]; r->z.q[0]=end;
                }
            }
            *audio++=signal/s->sub;
            *bridge++=sum/s->sub;
        }
        if (observe(s,out)) return tick+1;
    }
    return 0;
}
