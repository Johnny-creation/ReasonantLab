/* Six-finger vessel flute. Pressure/flow in SI, positive flow out of vessel.
 * All seven neck velocities and the common cavity pressure are solved at the
 * same time midpoint, including the nonlinear jet-edge pressure drop. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define PI 3.14159265358979323846
#define PORTS 7
#define NC 9
#define RING 1024

typedef struct {
    double area, mass, z, viscous, beta, end_ratio;
    double radiation_mass, radiation_z, radiation_g;
    double q, qr, gain, forcing, flux;
    double spread, fraction;
    int delay;
} Neck;

typedef struct {
    Neck neck[PORTS];
    double fs, rho, volume_compliance, feedback, width, height, growth;
    double p, speed, source, plume[4], stored;
    double jet[RING], air[RING], smooth[4], previous;
    int head, started;
} Vessel;

size_t ocarina_size(void) { return sizeof(Vessel); }

static inline double sq(double a) { return a*a; }
static inline double hi(double x, double y) { return x>y?x:y; }
static inline double lo(double x, double y) { return x<y?x:y; }

int ocarina_init(Vessel *v, const double *c, const double *table) {
    memset(v,0,sizeof *v);
    v->fs=c[0]; v->rho=c[2];
    v->volume_compliance=c[1]/(c[2]*sq(c[3]));
    v->width=c[5]; v->height=c[6]; v->feedback=c[7];
    v->growth=exp(.3*v->width/v->height);
    for (int i=0;i<PORTS;i++) {
        Neck *n=v->neck+i;
        n->area=table[3*i];
        double d=table[3*i+1], r=sqrt(n->area/PI);
        double distance=table[3*i+2];
        double travel=distance*v->fs/c[3];
        if (travel<1 || travel>=RING-1) return 1;
        n->delay=(int)travel;
        n->fraction=travel-n->delay;
        n->spread=c[2]/(4*PI*distance);
        /* Interior and exterior end corrections each use the low-ka
         * baffled aperture mass. Split the exterior into a radiation
         * parallel RL load with Re[Z]/Zc ~ (ka)^2/2. */
        double e=8/(3*PI);
        n->end_ratio=2*e*r/d;
        n->mass=c[2]*(d+e*r)/n->area;
        n->radiation_mass=c[2]*e*r/n->area;
        n->radiation_g=c[8]*n->area/(2*sq(e)*c[2]*c[3]);
        n->radiation_z=1/(n->radiation_g+.5/(v->fs*n->radiation_mass));
        n->z=2*v->fs*n->mass;
        /* One-point boundary layer approximation for a short neck.
         * The reference is broadband, common to all apertures. */
        n->viscous=c[8]*n->mass*(sqrt(2*c[4]*2*PI*1000.)/r + 8*c[4]/sq(r));
        n->beta=.5*c[2]/sq((i?.72:.60)*n->area);
    }
    return 0;
}

/* Exit split of a Bickley jet. The nozzle and edge are fixed to the vessel.
 * Partial windway occlusion introduces an extra quadratic pressure drop. */
static double jet_pressure(Vessel *v, double pressure, double inlet) {
    double u=sqrt(2*pressure/v->rho)*inlet/hypot(inlet,1-inlet);
    v->speed=u;
    double steps=lo(RING-2,2+.4*v->width*v->fs/(.4*hi(u,.01)));
    int k=(int)steps;
    double t=steps-k;
    int j=(v->head-k)&(RING-1);
    double sample=(1-t)*v->jet[j]+t*v->jet[(j-1)&(RING-1)];
    double eta=v->height*v->growth*sample/hi(1.,u)*v->feedback;
    double b=.4*v->height;
    double delta=4/PI*sqrt(2*v->width*v->height);
    double value=v->rho*delta*u*b/v->width*tanh((eta-.00010)/b);
    double pressure_jump=(value-v->source)*v->fs;
    v->source=value;
    return pressure_jump;
}

static void update_jet(Vessel *v, double inward) {
    double gain=1-exp(-4*.4*hi(1.,v->speed)/(.6*v->width*v->fs));
    double y=inward/v->neck[0].area;
    for (int i=0;i<4;i++) {
        v->plume[i]+=gain*(y-v->plume[i]);
        y=v->plume[i];
    }
    v->jet[v->head]=y;
}

static double listen(Vessel *v) {
    double value=v->air[v->head];
    v->air[v->head]=0;
    double y=(value-v->previous)*v->fs;
    v->previous=value;
    const double b=PI*20500/(v->fs+PI*20500);
    for (int i=0;i<4;i++) {
        y=v->smooth[i]+b*(y-v->smooth[i]);
        v->smooth[i]=2*y-v->smooth[i];
    }
    v->head=(v->head+1)&(RING-1);
    return y;
}

static double energy(const Vessel *v) {
    double e=v->volume_compliance*sq(v->p);
    for (int i=0;i<PORTS;i++) {
        const Neck *n=v->neck+i;
        e+=n->mass*sq(n->q)+n->radiation_mass*sq(n->qr);
    }
    return e*.5;
}

int ocarina_run(Vessel *v, int frames, const double *ctrl, double *pcm, double *trace,
                double *neck, double *probe) {
    int stride=(int)(v->fs/2400);
    const double zc=.5/(v->volume_compliance*v->fs);
    for (int step=0;step<frames;step++,ctrl+=NC,trace+=9,neck+=PORTS) {
        double integrated=0, work=0, linear=0, nonlinear=0;
        memset(neck,0,PORTS*sizeof(double));
        for (int k=0;k<stride;k++) {
            double act[NC], t=(k+.5)/stride;
            for (int i=0;i<NC;i++) act[i]=ctrl[i]+t*(ctrl[i+NC]-ctrl[i]);
            double source=probe ? (v->started?0:1) : jet_pressure(v,act[0],act[1]);
            for (int i=0;i<PORTS;i++) {
                Neck *n=v->neck+i;
                double leak=act[8]*1e-6/n->area;
                /* A variable transformer on the cavity side changes
                 * admittance without rescaling any stored kinetic energy. */
                double open=i ? lo(1,act[i+1]+leak*(1-act[i+1])) : 1;
                n->gain=sqrt(open*(1+n->end_ratio)/(1+n->end_ratio*sqrt(open)));
                n->forcing=n->z*n->q+n->radiation_z*n->qr-(i?0:source);
            }
            /* The pressure residual is strictly increasing. Evaluate the
             * quadratic neck roots at the common trial pressure. */
            double p=v->p;
            for (int iter=0;iter<6;iter++) {
                double q=0, dq=0;
                for (int i=0;i<PORTS;i++) {
                    Neck *n=v->neck+i;
                    double force=n->gain*p+n->forcing;
                    double D=n->z+n->radiation_z+n->viscous;
                    double s=sqrt(D*D+(probe?0:4*n->beta*fabs(force)));
                    n->flux=2*force/(D+s);
                    q+=n->gain*n->flux;
                    dq+=sq(n->gain)/s;
                }
                double delta=(p-v->p+zc*q)/(1+zc*dq);
                if (fabs(delta)<1e-11) break;
                if (iter==5) return step+1;
                p-=delta;
            }
            v->p=2*p-v->p;
            integrated+=p;
            for (int i=0;i<PORTS;i++) {
                Neck *n=v->neck+i;
                double flow=n->flux*n->gain;
                double exterior=n->radiation_z*(n->flux-n->qr);
                n->q=2*n->flux-n->q;
                n->qr+=exterior/(v->fs*n->radiation_mass);
                linear+=n->viscous*sq(n->flux)+n->radiation_g*sq(exterior);
                if (!probe) nonlinear+=n->beta*sq(n->flux)*fabs(n->flux);
                neck[i]+=flow;
                int j=(v->head+n->delay)&(RING-1);
                v->air[j]+=n->spread*flow*(1-n->fraction);
                v->air[(j+1)&(RING-1)]+=n->spread*flow*n->fraction;
            }
            double inward=-v->neck[0].flux;
            if (probe) *probe++=inward;
            update_jet(v,inward);
            work+=source*inward;
            double sample=listen(v);
            if ((k+1)%(stride/20)==0) *pcm++=sample;
            v->started=1;
        }
        for (int i=0;i<PORTS;i++) neck[i]/=stride;
        trace[0]=integrated/stride; trace[1]=-neck[0];
        trace[2]=v->speed; trace[3]=v->p;
        trace[4]=energy(v);
        if (!isfinite(trace[4]) || trace[4]>1) return step+1;
        trace[5]=work/v->fs; trace[6]=linear/v->fs; trace[7]=nonlinear/v->fs;
        trace[8]=trace[4]-v->stored-trace[5]+trace[6]+trace[7];
        v->stored=trace[4];
    }
    return 0;
}
