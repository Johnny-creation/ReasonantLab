/* Grand piano. All positions in metres, positive key travel down, hammer
 * travel up. No score, MIDI velocities or spectral targets enter this file.
 * No globals: an instance is a POD snapshot including the acoustic delay. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define KEYS 88
#define INPUTS 91
#define PORTS 88
#define BOARD 224
#define MODES 32
#define TAPS 112
#define RING 512
#define PI 3.14159265358979323846

typedef struct {
    int n;
    double scale[MODES], previous[MODES], q[MODES];
    double shape[MODES], k2[MODES], lift[MODES], end[MODES];
    double loss[MODES], curvature[MODES], damper[MODES], contact_mass;
    double load, tension_extra, T, EA4, elasticity[MODES];
} Wire;

typedef struct {
    int voices, damped, left, right;
    double blend, L, mass, area_E, mu, EI, offset, felt_K, felt_p;
    Wire strings[3];
    double tip, key, key_v, hammer, hammer_v, damper;
    int escaped, captured, latched, touched;
    double flight;
} Action;

typedef struct {
    Action action[KEYS];
#ifdef RL_UPRIGHT
    double practice,soft;
#endif
    double blow, escape, ratio, dip, dt;
    int substeps, ntaps, cursor, sostenuto;
    double board[BOARD], prev[BOARD], stiffness[BOARD], loss[BOARD], gain[BOARD];
    double project[PORTS][BOARD], radiate[TAPS][BOARD];
    int delays[TAPS];
    double air[RING], coupling;
} Piano;

size_t piano_bytes(void) { return sizeof(Piano); }
static double clamp(double x, double lo, double hi) {
    return x < lo ? lo : x > hi ? hi : x;
}
static double sinc(double x) { return fabs(x) < 1.e-9 ? 1. : sin(x)/x; }
static double square(double x) { return x*x; }

/* Exact free modes with exponentially matched poles. For a constant force
 * gain=(1-2*r*cos(w*dt)+r*r)/w^2 reproduces the static compliance. */
static void oscillator(double w, double dt, double rate, double *curvature,
                       double *loss, double *gain) {
    double r = exp(-rate*dt);
    *curvature = square(1-r) + 4*r*square(sin(.5*w*dt));
    *loss = r*r;
    *gain = *curvature/(w*w);
}

static void string_init(Action *a, Wire *s, int j, int modes, double dt, double T) {
    s->T = T*(1.0+.00068*(j-.5*(a->voices-1)));
    s->EA4 = a->area_E*.25;
    double mass = .5*a->mu*a->L;
    for (int n=1; n<=modes; ++n) {
        double k = n*PI/a->L, k2 = k*k;
        double w = sqrt((s->T+a->EI*k2)*k2/a->mu);
        if (w > 2*PI*15100) break;
        int m = s->n++;
        s->k2[m] = k2;
        /* Linear equilibrium lift x/L projected on fixed-end sines.
         * The same port derivative is used for drive and bridge force. */
        s->lift[m] = ((n&1) ? 2. : -2.)/(n*PI) * s->T/(s->T+a->EI*k2);
        s->end[m] = mass*w*w*s->lift[m];
        s->elasticity[m] = s->T/(s->T+a->EI*k2);
        s->shape[m] = sin(n*PI*a->offset)*sinc(.0014*k);
        double rate = .26 + .000035*w + 1.7e-9*w*w + 1.6e-8*a->EI*k2*w*w/s->T;
        oscillator(w, dt, rate, &s->curvature[m], &s->loss[m], &s->scale[m]);
        s->scale[m] /= mass;
        s->contact_mass += square(s->shape[m])*s->scale[m]/(dt*dt);
        /* Diagonal approximation to a finite dissipative pad at 19% L. */
        s->damper[m] = dt*(68.+185.*(1.-cos(2.*n*PI*.19)*sinc(.055*k)));
    }
}

int piano_init(Piano *p, const double *cfg, const double *key, const double *omega,
               const double *project, const double *air, const int *delays, int ntaps) {
    memset(p,0,sizeof(*p));
    p->blow=cfg[0]; p->escape=cfg[1]; p->dip=cfg[2];
    p->ratio=(p->blow-p->escape)/(.9*p->dip);
    p->substeps=(int)cfg[3]; p->dt=1./(48000*p->substeps);
    p->coupling=cfg[5]; p->ntaps=ntaps;
    if (ntaps>TAPS || cfg[4]>MODES) return 1;
    for (int t=0; t<ntaps; ++t) {
        if (delays[t]<=0 || delays[t]>=RING) return 2;
        p->delays[t] = delays[t];
    }
    memcpy(p->project, project, sizeof(p->project));
    memcpy(p->radiate, air, ntaps*BOARD*sizeof(double));
    for (int m=0; m<BOARD; ++m)
        oscillator(omega[m],p->dt,3.8+.013*omega[m],
                   &p->stiffness[m],&p->loss[m],&p->gain[m]);
    for (int i=0; i<KEYS; ++i, key+=15) {
        Action *a=&p->action[i];
        a->voices=(int)key[0]; a->damped=(int)key[1];
        a->left=(int)key[2]; a->right=(int)key[3]; a->blend=key[4];
        a->L=key[5]; a->mass=key[6]; a->area_E=key[7]; a->mu=key[8];
        a->EI=key[9]; a->offset=key[10]; a->felt_K=key[11]; a->felt_p=key[12];
        a->damper=a->damped ? 0. : .004;
        if (a->voices<1 || a->voices>3 || a->left<0 || a->right>=PORTS ||
            a->right<a->left) return 3;
        for (int j=0; j<a->voices; ++j)
            string_init(a, &a->strings[j], j, (int)cfg[4],p->dt,key[13]);
    }
    return 0;
}

static double dot(const double *x, const double *y, int n) {
    double r=0.;
    #pragma omp simd reduction(+:r)
    for (int i=0; i<n; ++i) r+=x[i]*y[i];
    return r;
}

/* Compress a finite felt crown against each independent wire. The
 * linearized implicit velocity term prevents chatter on the light treble
 * wires. Unilateral contact never pulls a separating string. */
static double felt(Piano *p, Action *a, double shift) {
    double total=0.;
    for (int j=0; j<a->voices; ++j) {
        Wire *s=&a->strings[j];
        double up=dot(s->shape,s->q,s->n);
        double gap=a->hammer-p->blow-up;
        s->load=0.;
        if (gap<=0.) continue;
        double speed=a->hammer_v-(up-dot(s->shape,s->previous,s->n))/p->dt;
#ifdef RL_UPRIGHT
        /* The practice strip adds compliance in series. For equal power
           exponents a fixed extra travel multiplies the compliance. */
        double f=a->felt_K*pow(gap/(1.+1.98*shift),a->felt_p)/a->voices;
#else
        double weight = (a->voices>1 && j==0) ? clamp(2.-2.*shift,0.,1.) : 1.;
        double f=a->felt_K*pow(gap,a->felt_p)*(1.-.24*shift)*weight/a->voices;
#endif
        double slope=a->felt_p*f/gap;
        double drag=.105*f;
        double compliance=s->contact_mass + a->voices/a->mass;
        s->load=clamp((f+drag*speed)/(1.+p->dt*compliance*(drag+.26*p->dt*slope)),
                      0.,1.e6);
        total+=s->load;
    }
    return total;
}

enum { VIB, KEY, HAMMER, SPEED, FELT, DAMPER, ESCAPED, CHECKED, IMPACT, JACK,
       TENSION, FLIGHT, TRACE_FIELDS };

#ifdef RL_UPRIGHT
#include "upright_action.h"
#else
/* Reduced action. Whippen and shank lever arms are rigid, with their
 * inertias referred to key front and hammer tip. The jack, repetition
 * support, keybed and moving backcheck are unilateral contacts. */
static double action_step(Piano *p, Action *a, double goal, double shift,
                          double *trace, double *reaction) {
    double dt=p->dt;
    a->tip += clamp(goal-a->tip,-1.8*dt,1.5*dt);
    double x=a->key, v=a->key_v, h=a->hammer, vh=a->hammer_v;
    double finger=a->tip>x ? fmax(0.,32000.*(a->tip-x)-5.*v) : 0.;
    *reaction+=finger;
    double height=x*p->ratio;
    if (!a->escaped && x>=.0063 && fmax(h,height)>=p->blow-p->escape) {
        a->escaped=1;
        a->flight=0.;
        a->touched=0;
    }
    if (x<.0072) a->captured=0;
    if (a->escaped && x<.0063 && h<p->blow-p->escape && height<=h+.00003) a->escaped=0;
    double push=0.;
    if (!a->escaped && height>=h)
        push=fmax(0.,14500.*(height-h)+14.*(v*p->ratio-vh));
    double support=0.;
    if (a->escaped && !a->captured) {
        double rail=fmin(p->blow-2.*p->escape,height+.0005);
        if (rail>h)
            support=fmax(0.,.96*9.81*a->mass+10.*(rail-h)
                         +.14*((rail<height+.0005 ? 0. : v*p->ratio)-vh));
    }
    double load=0.;
    if (h>p->blow-.008) {
        load=felt(p,a,shift);
        if (load>0. && !a->touched) {
            trace[IMPACT*KEYS]=vh;
            trace[FLIGHT*KEYS]=a->flight;
            a->touched=1;
        }
    }
    if (a->escaped && !a->touched) a->flight+=dt;
    trace[FELT*KEYS]+=load;
    trace[JACK*KEYS]+=push;
    double bed=x>p->dip ? fmax(0.,87000.*(x-p->dip)+85.*v) : 0.;
    /* Key front preload includes counterweight and damper underlever. */
    double preload=a->escaped ? .28+12.*x : fmax(.015,.49-9.81*p->ratio*a->mass);
    if (a->damped && x>.004 && a->damper<.004) preload+=.085;
    double lever=height+.0005<p->blow-2.*p->escape ? p->ratio : 0.;
    double acceleration=(finger-bed-preload-1.35*v-p->ratio*push-lever*support)/.057;
    a->key_v+=dt*acceleration;
    a->key+=dt*a->key_v;
    if (a->key<=0.) a->key=a->key_v=0.;
    if (a->captured) {
        a->hammer=p->blow-.015;
        a->hammer_v=0.;
    } else {
        a->hammer_v+=dt*((push+support-load-.0045*vh)/a->mass-9.81);
        a->hammer+=dt*a->hammer_v;
        if (a->escaped && x>.0072 && vh<0. && a->hammer<=p->blow-.015) {
            a->captured=1; a->hammer=p->blow-.015; a->hammer_v=0.;
        }
        if (a->hammer<=0.) a->hammer=a->hammer_v=0.;
    }
    return load;
}

#endif
static double wire_step(Wire *s, double bridge, double damping) {
    double slope=0., force=0.;
    #pragma omp simd reduction(+:slope)
    for (int m=0; m<s->n; ++m) {
        double q=s->q[m]-s->lift[m]*bridge;
        slope+=s->k2[m]*q*q;
    }
    s->tension_extra=s->EA4*slope;
    double extra=s->tension_extra/s->T;
    #pragma omp simd reduction(+:force)
    for (int m=0; m<s->n; ++m) {
        double q=s->q[m], relative=q-s->lift[m]*bridge;
        double v=(s->loss[m]-damping*s->damper[m])*(q-s->previous[m]);
        double restore=relative*(1.+extra*s->elasticity[m]);
        s->previous[m]=q;
        s->q[m]=q+v-s->curvature[m]*restore+s->scale[m]*s->shape[m]*s->load;
        force+=s->end[m]*restore;
    }
    s->load=0.;
    return force;
}

/* Reciprocal sparse bridge interpolation. Port force = transpose of the
 * displacement map. Radiation is read-only and has no added modal load. */
static void board_step(Piano *p, const double *port_force) {
    double f[BOARD]={0.}, acceleration[BOARD];
    for (int j=0; j<PORTS; ++j)
        #pragma omp simd
        for (int m=0; m<BOARD; ++m)
            f[m]+=port_force[j]*p->project[j][m];
    for (int m=0; m<BOARD; ++m) {
        double q=p->board[m], v=q-p->prev[m];
        double dv=(p->loss[m]-1.)*v - p->stiffness[m]*q + p->gain[m]*f[m];
        p->prev[m]=q; p->board[m]=q+v+dv;
        acceleration[m]=dv/(p->dt*p->dt*p->substeps);
    }
    for (int t=0; t<p->ntaps; ++t)
        p->air[(p->cursor+p->delays[t])%RING]+=dot(acceleration,p->radiate[t],BOARD);
}

int piano_run(Piano *p, int frames, const double *ctrl, double *audio,
              double *reaction, double *trace) {
    int steps=20*p->substeps;
    for (int tick=0; tick<frames; ++tick, ctrl+=INPUTS, trace+=TRACE_FIELDS*KEYS,
         reaction+=INPUTS) {
        double damping[KEYS];
#ifdef RL_UPRIGHT
        p->practice+=.021*(ctrl[89]-p->practice);
        p->soft+=.012*(ctrl[88]-p->soft);
        int sostenuto=0;
#else
        int sostenuto=ctrl[89]>.5;
#endif
        for (int i=0; i<KEYS; ++i) {
            Action *a=&p->action[i];
            if (a->damped) {
                if (sostenuto && !p->sostenuto) a->latched=a->damper>.0025;
                if (!sostenuto) a->latched=0;
                double lift=fmax(a->latched,clamp((a->key-.0038)/.0054,0.,1.));
                double pedal=clamp((ctrl[90]-.2)/.8,0.,1.);
                double distance=.004*fmax(lift,pedal);
                a->damper+=.15*(distance-a->damper);
                if (pedal>lift) reaction[90]+=.124;
            }
            damping[i]=square(fmax(0.,1.-a->damper/.0022));
        }
        p->sostenuto=sostenuto;
        reaction[88]=11.*ctrl[88]; reaction[89]=8.*ctrl[89]; reaction[90]+=10.*ctrl[90];
        for (int step=0; step<steps; ++step) {
            double bridge[PORTS], force[PORTS]={0.};
            for (int j=0; j<PORTS; ++j)
                bridge[j]=p->coupling*dot(p->project[j],p->board,BOARD);
            for (int i=0; i<KEYS; ++i) {
                Action *a=&p->action[i];
                double target=ctrl[i]+(ctrl[i+INPUTS]-ctrl[i])*(step+1)/steps;
#ifdef RL_UPRIGHT
                if (target>0. || a->tip || a->key || a->hammer || a->escaped || p->soft>.00001)
                    action_step(p,a,target,p->soft,trace+i,reaction+i);
#else
                if (target>0. || a->tip || a->key || a->hammer || a->escaped)
                    action_step(p,a,target,ctrl[88],trace+i,reaction+i);
#endif
                double x=bridge[a->left]+a->blend*(bridge[a->right]-bridge[a->left]);
                double f=0.;
                for (int j=0; j<a->voices; ++j) {
                    Wire *s=&a->strings[j];
                    f+=wire_step(s,x,damping[i])-s->T*x/a->L;
                }
                force[a->left]+=p->coupling*(1.-a->blend)*f;
                force[a->right]+=p->coupling*a->blend*f;
            }
            board_step(p,force);
            if ((step+1)%p->substeps==0) {
                *audio++=p->air[p->cursor];
                p->air[p->cursor]=0.;
                p->cursor=(p->cursor+1)%RING;
            }
        }
        for (int i=0; i<KEYS; ++i) {
            Action *a=&p->action[i];
            reaction[i]/=steps;
            trace[KEY*KEYS+i]=a->key;
            trace[HAMMER*KEYS+i]=a->hammer;
            trace[SPEED*KEYS+i]=a->hammer_v;
            trace[FELT*KEYS+i]/=steps;
            trace[JACK*KEYS+i]/=steps;
            trace[ESCAPED*KEYS+i]=a->escaped;
            trace[CHECKED*KEYS+i]=a->captured;
            trace[DAMPER*KEYS+i]=a->damper;
            for (int j=0; j<a->voices; ++j) {
                Wire *s=&a->strings[j];
                trace[VIB*KEYS+i]+=dot(s->q,s->shape,s->n)/a->voices;
                trace[TENSION*KEYS+i]+=s->tension_extra/a->voices;
                if (!(s->tension_extra<.35*s->T)) return tick+1;
            }
        }
    }
    return 0;
}

/* Read-only geometric and energy observation. Fixed capacity leaves unused
 * wire slots at zero. The terminal point follows the bridge displacement. */
void piano_observe(const Piano *p, double *samples, int count, double *modes,
                   double *energy) {
    memcpy(modes,p->board,BOARD*sizeof(double));
    for (int i=0; i<KEYS; ++i) {
        const Action *a=&p->action[i];
        double left=dot(p->project[a->left],p->board,BOARD);
        double right=dot(p->project[a->right],p->board,BOARD);
        double bridge=p->coupling*(left+a->blend*(right-left));
        for (int j=0;j<a->voices;++j) {
            const Wire *s=&a->strings[j];
            double *y=samples+(3*i+j)*count;
            double potential=0., kinetic=0., slope=0.;
            for (int m=0;m<s->n;++m) {
                double q=s->q[m]-s->lift[m]*bridge;
                for (int l=1;l<count-1;++l)
                    y[l]+=q*sin(PI*(m+1)*l/(count-1));
                kinetic+=square((s->q[m]-s->previous[m])/p->dt);
                potential+=s->k2[m]*q*q*(s->T+a->EI*s->k2[m]);
                slope+=s->k2[m]*q*q;
            }
            for (int l=1;l<count;++l) y[l]+=bridge*l/(count-1);
            energy[3*i+j]=.25*a->L*(a->mu*kinetic+potential+.5*s->EA4*slope*slope)
                          +.5*s->T*bridge*bridge/a->L;
        }
    }
}
