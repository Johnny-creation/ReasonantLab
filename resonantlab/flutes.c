/* Transverse flute. SI, pressure-wave variables, midpoint lumped impedances.
 * No global mutable state. Positive flow at the mouth goes into the bore.
 * All other outlet flows point out of it. See docs/flutes.zh.md. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define PI 3.14159265358979323846
#define PLANES 40
#define CHANNELS 16
#define DELAY 64
#define TRAVEL 1024
#define AIR 1024
#define TRACE 13

typedef struct {
    double q[DELAY], thiran, low[4];
} Wave;

typedef struct {
    Wave right, left;
    int length, cursor;
    double Y, a, b[5];  /* admittance, fractional delay coefficient, losses */
} Segment;

typedef struct {
    double z, L, R, qr; /* midpoint resistance, acoustic mass, asymptote, flow */
} Radiation;

typedef struct {
    int port, copies, delay;
    double S, L, C, Lo, resistance;
    double p, q, qo;            /* chimney pressure and two inertial flows */
    double aperture, slope;     /* key motion */
    double spread, fraction;
    Radiation rad;
} Junction;

typedef struct {
    int n, ports, tick, write, at, started;
    Segment seg[PLANES];
    Junction node[PLANES];
    double fs, rho, c, width, feedback, blend[4];
    double arrival[AIR], transit[TRAVEL], previous, air_lp[4];
    double speed, source, convected[4], amplitude, velocity;
    double mass, damping, stiffness, cubic, film_x, film_v, k, pressure;
    double energy, work, loss, vortex, film_loss, tension_work;
} Wind;

size_t wind_size(void) { return sizeof(Wind); }

static inline double sq(double x) { return x*x; }
static inline double min2(double x, double y) { return x < y ? x : y; }
static inline double max2(double x, double y) { return x > y ? x : y; }

/* Low-ka Padé approximation: Z = R (sL)/(R+sL). */
static void radiator(Radiation *r, double a, double area, double end, const Wind *w) {
    r->L = w->rho*end*a/area;
    r->R = 4*end*end*w->rho*w->c/area;
    r->z = 1/(1/r->R + .5/(w->fs*r->L));
}

int wind_init(Wind *w, int n, int ports, const double *profile, const double *config) {
    if (n<3 || n>PLANES || ports<1 || ports>CHANNELS) return 1;
    memset(w, 0, sizeof *w);
    w->n=n; w->ports=ports;
    w->fs=config[0]; w->rho=config[1]; w->c=config[2];
    w->width=config[3]; w->feedback=config[4];
    w->mass=config[6]; w->damping=config[7];
    w->stiffness=config[6]*sq(2*PI*config[8]); w->cubic=config[9];
    /* Positive real fit of (1+j)sqrt(f), 140 Hz..8 kHz. */
    const double poles[4]={120,700,3200,30000};
    const double weights[5]={4.86712709,10.60018583,18.55339583,40.69656786,302.21180529};
    for (int j=0;j<4;j++) w->blend[j]=PI*poles[j]/(w->fs+PI*poles[j]);
    for (int i=0;i<n;i++) {
        const double *p=profile+9*i;
        Junction *v=&w->node[i];
        double r=p[2];
        if (i==n-1) r=p[1];
        if (r>0) {
            v->copies=(int)p[6]; v->port=(int)p[7];
            v->S=PI*r*r;
            if (v->port>ports || v->port < -1) return 2;
            double end=i==n-1 ? .6133 : .8216-.47*pow(r/(p[1]+p[3]),.8);
            if (p[8]) end=.82; /* lip and head baffle */
            radiator(&v->rad,r,v->S,end,w);
            v->L=w->rho*((p[8]?1:.5)*p[3]+p[4])/v->S;
            v->Lo=w->rho*.5*p[3]/v->S;
            v->C=v->S*p[3]/(w->rho*sq(w->c));
            v->resistance=.002*w->rho*w->c/v->S;
            /* 1 m from the mouth, perpendicular to the axis. */
            double distance=hypot(p[0],1.);
            double travel=distance*w->fs/w->c;
            v->delay=(int)travel; v->fraction=travel-v->delay;
            if (v->delay<1 || v->delay+1>=AIR) return 3;
            v->spread=w->rho/(4*PI*distance);
        }
        if (i==n-1) break;
        Segment *s=&w->seg[i];
        double length=p[9]-p[0]+.5*(p[5]+p[14]);
        double a=sqrt(p[1]*p[10]);
        double samples=length*w->fs/w->c;
        if (samples<1 || samples>=DELAY) return 4;
        s->Y=PI*a*a/(w->rho*w->c);
        s->length=(int)samples;
        double d=samples-s->length;
        s->a=(1-d)/(1+d);
        double loss=config[5]*length*(1+.4/sqrt(.71))*sqrt(PI*1.51e-5)/(a*w->c);
        double total=0;
        for (int j=0;j<5;j++) total+=(s->b[j]=weights[j]*loss);
        if (total>=1) return 5;
    }
    return 0;
}

/* Bilinear low pass sections in parallel. Positive weights and a direct
 * path ensure |H| <= 1. Loss excludes energy retained by the filter. */
static inline double arrive(Wind *w, const Segment *s, Wave *a) {
    double x=a->q[s->cursor];
    double y=s->a*x+a->thiran;
    a->thiran=x-s->a*y;
    double out=(1-s->b[0])*y;
    double delta=0;
    for (int j=0;j<4;j++) {
        double u=a->low[j]+w->blend[j]*(y-a->low[j]);
        a->low[j]=2*u-a->low[j];
        out+=s->b[j+1]*(u-y);
        delta+=2*s->b[j+1]*u*(y-u);
    }
    w->loss+=s->Y*(sq(y)-sq(out)-delta);
    return out;
}

static inline void emit(Wind *w, const Junction *v, double flow) {
    int i=(w->at+v->delay)&(AIR-1);
    w->arrival[i]+=flow*v->spread*(1-v->fraction);
    w->arrival[(i+1)&(AIR-1)]+=flow*v->spread*v->fraction;
}

static inline void radiate(Wind *w, Junction *v, double q) {
    Radiation *r=&v->rad;
    double p=r->z*(q-r->qr);
    r->qr+=p/(w->fs*r->L);
    w->loss+=(v->copies>0?v->copies:1)*sq(p)/r->R;
}

/* Auvray-type jet drive with Bernoulli speed, delayed transverse
 * disturbance, Bickley jet splitting and a finite convection bandwidth.
 * No start impulse: time-varying inflow past an offset lip seeds feedback. */
static double jet(Wind *w, double pressure, double angle, double h) {
    double u=sqrt(2*pressure/w->rho);
    double b=.4*h;
    w->speed=u;
    double tau=min2(TRAVEL-2,2.+.40*w->fs*w->width/(.4*max2(.01,u)));
    int m=(int)tau;
    double f=tau-m;
    int a=(w->write-m)&(TRAVEL-1);
    double v=(1-f)*w->transit[a]+f*w->transit[(a-1)&(TRAVEL-1)];
    /* Finite width limits growth and the response at high Strouhal number. */
    double grow=exp(min2(2.4,.3*w->width/max2(.0001,h)));
    double eta=w->feedback*h*grow*v/max2(u,1.);
    double y=.0001+w->width*tan(angle*PI/180);
    double separation=4/PI*sqrt(2*h*w->width);
    double drive=w->rho*separation*u*b/w->width*tanh((eta-y)/max2(1e-6,b));
    double jump=(drive-w->source)*w->fs;
    w->source=drive;
    return jump;
}

/* Series mouth mass, exterior radiation and a vena-contracta pressure
 * loss. The stable quadratic root also applies at zero velocity. */
static double mouth(Wind *w, Junction *v, double supply, double Y, double B,
                    int probing) {
    double Z=2*w->fs*v->L;
    double R=Z+v->rad.z+v->resistance+1/Y;
    double F=supply+Z*v->q+v->rad.z*v->rad.qr-B/Y;
    double beta=probing ? 0 : .5*w->rho/sq(.6*v->S);
    double q=2*F/(R+sqrt(sq(R)+4*beta*fabs(F)));
    v->q=2*q-v->q;
    w->amplitude=q;
    /* Acoustic velocity through the exposed fraction of the embouchure. */
    w->velocity=q/(v->S*(w->ports==16?.54:.75));
    /* Approximate a spread of convection times with four relaxation
     * poles. The mean of the cascade plus the pure delay is W/(.4 U). */
    double rate=1-exp(-4*.4*max2(1.,w->speed)/(.6*w->width*w->fs));
    double y=w->velocity;
    for (int j=0;j<4;j++) {
        w->convected[j]+=rate*(y-w->convected[j]);
        y=w->convected[j];
    }
    w->transit[w->write]=y;
    w->write=(w->write+1)&(TRAVEL-1);
    w->work+=supply*q;
    w->vortex+=beta*sq(q)*fabs(q);
    w->loss+=sq(q)*v->resistance;
    radiate(w,v,q);
    emit(w,v,-q);
    return (B+q)/Y;
}

/* One elastic mode under the pressure at the top of the branch.
 * The divided difference of the quartic potential accounts for all work
 * in the conservative spring. The scalar Newton problem is monotone. */
static double membrane(Wind *w, Junction *v, double tension, double p0, double z) {
    double dt=1/w->fs, x=w->film_x;
    if (tension<=0) {
        /* Inserting the rigid stop consumes the residual mode energy. */
        w->film_loss+=w->fs*(.5*(w->mass+v->Lo*sq(v->S))*sq(w->film_v)
                    +.5*w->k*sq(x)+.25*w->cubic*sq(sq(x)));
        w->film_x=w->film_v=w->k=0;
        return 0;
    }
    double k=w->stiffness*tension;
    w->tension_work+=w->fs*.5*(k-w->k)*sq(x);
    w->k=k;
    double inertia=2*w->fs*(w->mass+v->Lo*sq(v->S));
    double resistance=inertia+w->damping+z*sq(v->S);
    double force=p0*v->S+inertia*w->film_v;
    double speed=w->film_v;
    for (int j=0;j<5;j++) {
        double y=x+dt*speed;
        double F=(x+y)*(.5*k+.25*w->cubic*(sq(x)+sq(y)));
        double dF=.5*k+.25*w->cubic*(sq(x)+2*x*y+3*sq(y));
        double step=(resistance*speed+F-force)/(resistance+dt*dF);
        speed-=step;
        if (fabs(step)<1e-13) break;
    }
    w->film_v=2*speed-w->film_v;
    w->film_x=x+dt*speed;
    w->film_loss+=w->damping*sq(speed);
    return speed*v->S;
}

/* The bore supplies p=(B-n*q)/Y to n identical T sections in parallel.
 * Reduce one side branch to a Thevenin pressure p0 and impedance z.
 * A lossless variable transformer permits partial closure without changing
 * a capacitor or an inductor while it stores energy. */
static double hole(Wind *w, Junction *v, double Y, double B, double target, double extra) {
    double z0=v->copies/Y;
    double zi=2*w->fs*v->L;
    double zc=.5/(w->fs*v->C);
    double p0=v->p+zc*(B/Y+zi*v->q-v->p)/(zi+z0+zc);
    double z=zc*(zi+z0)/(zi+z0+zc);
    double flow;
    if (v->port==-1) {
        flow=membrane(w,v,extra,p0,z);
        w->pressure=p0-z*flow;
    } else {
        if (!w->started) v->aperture=target;
        if (w->ports==16) {
            /* reduced return spring and key linkage, near critical damping */
            double h=2*PI*125/w->fs;
            v->slope+=h*(target-v->aperture-1.85*v->slope);
            v->aperture+=h*v->slope;
        } else v->aperture=target;
        double leak=(w->ports==16) ? extra*1e-6/v->S : 0.;
        double m=sqrt(min2(1,max2(0,v->aperture)*(1-leak)+leak));
        double zo=2*w->fs*v->Lo;
        double qo=(m*p0+zo*v->qo+v->rad.z*v->rad.qr)
                  /(zo+v->rad.z+v->resistance+z*m*m);
        flow=m*qo;
        v->qo=2*qo-v->qo;
        radiate(w,v,qo);
        w->loss+=v->copies*v->resistance*sq(qo);
    }
    double p=p0-z*flow;
    double q=(B/Y+zi*v->q-p)/(zi+z0);
    v->p=2*p-v->p;
    v->q=2*q-v->q;
    emit(w,v,v->copies*flow);
    return B/Y-z0*q;
}

static double stored(const Wind *w) {
    double total=0;
    for (int i=0;i<w->n;i++) {
        const Junction *v=&w->node[i];
        int count=v->copies>0?v->copies:1;
        total+=.5*count*(v->L*sq(v->q)+v->Lo*sq(v->qo)+v->C*sq(v->p)
                        +v->rad.L*sq(v->rad.qr));
        if (v->port==-1)
            total+=.5*(w->mass+v->Lo*sq(v->S))*sq(w->film_v)
                 +.5*w->k*sq(w->film_x)+.25*w->cubic*sq(sq(w->film_x));
        if (i==w->n-1) break;
        const Segment *s=&w->seg[i];
        double e=0;
        for (int k=0;k<s->length;k++) e+=sq(s->left.q[k])+sq(s->right.q[k]);
        if (s->a<1) e+=(sq(s->left.thiran)+sq(s->right.thiran))/(1-sq(s->a));
        for (int j=0;j<4;j++)
            e+=s->b[j+1]*.5*(1/w->blend[j]-1)*(sq(s->left.low[j])+sq(s->right.low[j]));
        total+=s->Y*e/w->fs;
    }
    return total;
}

/* A causal broadside microphone. Differentiate delayed monopole flows,
 * then suppress high-frequency content before returning samples at 48 kHz. */
static inline double microphone(Wind *w) {
    double a=w->arrival[w->at];
    w->arrival[w->at]=0;
    w->at=(w->at+1)&(AIR-1);
    double u=w->fs*(a-w->previous);
    w->previous=a;
    const double k=PI*20500/(w->fs+PI*20500);
    for (int j=0;j<4;j++) {
        u=w->air_lp[j]+k*(u-w->air_lp[j]);
        w->air_lp[j]=2*u-w->air_lp[j];
    }
    return u;
}

static inline double interpolate(const double *x, int k, int width, double t) {
    return x[k]+t*(x[k+width]-x[k]);
}

int wind_run(Wind *w, int steps, const double *ctrl, double *pcm, double *trace,
             double *opening, double *probe) {
    int stride=(int)(w->fs/2400), width=w->ports+4;
    for (int frame=0;frame<steps;frame++,ctrl+=width,trace+=TRACE,opening+=w->ports) {
        double pressure=0, flow=0;
        w->work=w->loss=w->vortex=w->film_loss=w->tension_work=0;
        for (int k=0;k<stride;k++) {
            double t=(k+.5)/stride;
            double source=probe ? (!w->started?1:0) :
                jet(w,interpolate(ctrl,0,width,t),interpolate(ctrl,1,width,t),
                    .001*interpolate(ctrl,2,width,t));
            double extra=interpolate(ctrl,width-1,width,t);
            double a=arrive(w,w->seg,&w->seg[0].right);
            double b=arrive(w,w->seg,&w->seg[0].left);
            w->seg[0].right.q[w->seg[0].cursor]=b;  /* rigid stopper */
            for (int i=1;i<w->n;i++) {
                Segment *l=&w->seg[i-1], *r=&w->seg[i];
                Junction *v=&w->node[i];
                double next=0;
                /* The left-going incident wave was read at the preceding
                 * plane. Writes here must be delayed until both reads. */
                double p;
                if (i==w->n-1) {
                    double out=(2*a+v->rad.z*v->rad.qr)/(1/l->Y+v->rad.z);
                    p=2*a-out/l->Y;
                    radiate(w,v,out);
                    emit(w,v,out);
                } else {
                    next=arrive(w,r,&r->right);
                    b=arrive(w,r,&r->left);
                    double Y=l->Y+r->Y, B=2*(a*l->Y+b*r->Y);
                    if (i==1) {
                        p=mouth(w,v,source,Y,B,probe!=NULL);
                        pressure+=p;
                        flow+=w->amplitude;
                        if (probe) *probe++=w->amplitude;
                    } else if (v->copies) {
                        double target=v->port>0?interpolate(ctrl,2+v->port,width,t):1;
                        p=hole(w,v,Y,B,target,extra);
                        if (v->port>0) opening[v->port-1]=min2(1,max2(0,v->aperture));
                    } else p=B/Y;
                    r->right.q[r->cursor]=p-b;
                }
                l->left.q[l->cursor]=p-a;
                a=next;
                if (++l->cursor==l->length) l->cursor=0;
            }
            double sample=microphone(w);
            if ((k+1)%(stride/20)==0) *pcm++=sample;
            w->started=1;
        }
        double energy=stored(w);
        if (!isfinite(energy) || energy>5.) return frame+1;
        trace[0]=pressure/stride; trace[1]=flow/stride;
        trace[2]=w->film_x; trace[3]=w->film_v; trace[4]=w->pressure;
        trace[5]=w->speed; trace[6]=w->work/w->fs; trace[7]=w->vortex/w->fs;
        trace[8]=w->film_loss/w->fs; trace[9]=energy;
        trace[10]=w->tension_work/w->fs; trace[11]=w->loss/w->fs;
        trace[12]=energy-w->energy-trace[6]-trace[10]+trace[7]+trace[8]+trace[11];
        w->energy=energy;
    }
    return 0;
}
