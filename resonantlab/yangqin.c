// Yangqin, SI throughout. String velocity and displacement point upward.
// Generalized coordinates use absolute sine amplitudes so that the inertia
// matrix is diagonal. Only the strain and loss use motion relative to the
// bridge. All boundary loads follow from virtual work in those coordinates.
#include <math.h>
#include <stddef.h>
#include <string.h>

enum {WIRES=134, RANK=47, PLATE=48, M=16, HALF=2, NODES=17, HITS=16};
static const double PI = 3.141592653589793;

typedef struct {
    int count;
    double L, mass, sensorLift, elongation;
    double u[M], v[M], C[M], K[M], B[M], drag[M], sensor[M], k2[M];
} Span;
typedef struct {
    Span span[HALF];
    double x, y, T, EAperL, radius;
    int row;
} Strand;
typedef struct {
    double z, v;
} Hammer;
typedef struct {
    double w2, drag, radiation, shape[RANK], u, v;
} PlateMode;
typedef struct {
    Strand wire[WIRES];
    Hammer hammer[2];
    PlateMode mode[PLATE];
    double step, flex, rest, lastFlow, invCount[RANK];
    double b[RANK], bv[RANK], load[RANK], mute;
    int substeps, probe;
} State;

size_t yang_bytes(void) {return sizeof(State);}

int yang_init(State *s, const double *cfg, const double *data, const double *modes) {
    memset(s,0,sizeof(*s));
    s->flex=cfg[0];
    s->probe=(int)cfg[3];
    s->substeps=(int)cfg[1];
    s->step=1./(48000*s->substeps);
    s->rest=cfg[2];
    s->hammer[0].z=s->hammer[1].z=s->rest;
    for(int k=0;k<PLATE;k++,modes+=RANK+3) {
        PlateMode *p=&s->mode[k];
        p->w2=modes[0]*modes[0];
        p->drag=2*modes[1];
        p->radiation=modes[2];
        memcpy(p->shape,modes+3,sizeof(p->shape));
        if(modes[0]*s->step>1.55) return 1;
    }
    for(int i=0;i<WIRES;i++,data+=11) {
        Strand *r=&s->wire[i];
        r->row=(int)data[0];
        if(r->row<0 || r->row>=RANK) return 1;
        r->x=data[2]; r->y=data[3]; r->T=data[7];
        r->EAperL=data[9]/(data[4]+data[5]); r->radius=data[10];
        s->invCount[r->row]++;
        for(int side=0;side<2;side++) {
            Span *p=&r->span[side];
            p->L=data[4+side];
            p->mass=data[6]*p->L*.5;
            p->sensorLift=.69;
            for(int n=0;n<M;n++) {
                double phase=(n+1)*PI, k=phase/p->L;
                p->k2[n]=k*k;
                p->C[n]=2./phase;
                p->K[n]=k*k/data[6];
                p->B[n]=p->K[n]*k*k*data[8];
                double omega2=p->K[n]*r->T+p->B[n];
                // Use the same modal bandwidth for all integration rates.
                if(omega2>pow(2*PI*10800.,2)) break;
                p->drag[n]=2.*(1.25+2.15e-8*omega2);
                p->sensor[n]=sin(phase*.31);
                p->sensorLift-=p->sensor[n]*p->C[n];
                p->count++;
            }
            if(!p->count) return 1;
        }
    }
    for(int j=0;j<RANK;j++) s->invCount[j]=1./s->invCount[j];
    return 0;
}

// Elastic predictor for all strings. Stretch couples the spans even without
// bridge motion. Elongation was evaluated at the preceding drift.
static int predict(State *s) {
    memset(s->load,0,sizeof(s->load));
    for(int i=0;i<WIRES;i++) {
        Strand *r=&s->wire[i];
        int j=r->row;
        double b=s->b[j], bv=s->bv[j], force=0.;
        double T=r->T+r->EAperL*(r->span[0].elongation+r->span[1].elongation);
        if(!(T<2.5*r->T)) return 1;
        for(int side=0;side<2;side++) {
            Span *p=&r->span[side];
            double sum=0.;
            for(int n=0;n<p->count;n++) {
                double q=p->u[n]-p->C[n]*b;
                double v=p->v[n]-p->C[n]*bv;
                double a=-(T*p->K[n]+p->B[n])*q-(p->drag[n]+s->mute)*v;
                p->v[n]+=s->step*a;
                sum+=p->C[n]*a;
            }
            force-=p->mass*sum+T*b/p->L;
        }
        s->load[j]+=force;
    }
    return 0;
}

typedef struct {
    Span *span;
    double phi[M], lift, inv, bias, force;
    int row;
} Hit;

// A compliant cantilever per hand, condensed to its tip. Solve unilateral
// pad impedances and simultaneous wire loads by projected Gauss-Seidel.
// The supports enter as prescribed displacements for this contact substep.
static double strike(State *s, int hand, const double *u, double baseRate,
                     double *counts, double *trace, double *contacts) {
    Hammer *tip=&s->hammer[hand];
    double dt=s->step, hardness=u[3], x=u[0], y=u[1], target=u[2];
    if(hardness<=0.) {
        tip->z=s->rest; tip->v=0.;
        return 0.;
    }
    const double mass=.00185, dash=.54;
    double mobility=dt/(mass+dt*(dash+dt*s->flex));
    double v=mobility*(tip->v*mass/dt+s->flex*(target-tip->z)+dash*baseRate);
    double padK=17200.*hardness, padD=.24*sqrt(hardness), Z=padD+dt*padK;
    Hit hit[HITS];
    int m=0;
    if(tip->z<.009 || tip->z+dt*v<.009) {
        for(int i=0;i<WIRES && m<HITS;i++) {
            Strand *r=&s->wire[i];
            double dy=r->y-y;
            if(fabs(dy)>.0047) continue;
            double dx=x-r->x, dist=fabs(dx);
            Span *p=&r->span[dx>0.];
            if(dist<.009 || dist>p->L-.004) continue;
            Hit *a=&hit[m];
            a->span=p; a->row=r->row; a->force=0.;
            double frac=dist/p->L, lift=1.-frac;
            double disp=0., speed=0., mob=0.;
            for(int n=0;n<p->count;n++) {
                double phi=sin(PI*(n+1)*frac);
                a->phi[n]=phi;
                lift-=phi*p->C[n];
                disp+=phi*p->u[n]; speed+=phi*p->v[n]; mob+=phi*phi;
            }
            a->lift=lift;
            disp+=lift*s->b[r->row]; speed+=lift*s->bv[r->row];
            double penetration=disp+r->radius-tip->z-6.*dy*dy;
            if(penetration+dt*(speed-v)<=0.) continue;
            a->inv=1./(1.+Z*(mobility+dt*mob/p->mass));
            a->bias=padK*penetration+Z*(speed-v);
            m++;
        }
    }
    double total=0.;
    for(int k=0;k<5;k++) {
        for(int i=0;i<m;i++) {
            Hit *a=&hit[i];
            total-=a->force;
            a->force=fmax(0., (a->bias-Z*mobility*total)*a->inv);
            total+=a->force;
        }
    }
    int active=0;
    for(int i=0;i<m;i++) {
        Hit *a=&hit[i];
        active+=a->force>0.;
        double imp=-dt*a->force/a->span->mass;
        for(int n=0;n<a->span->count;n++) a->span->v[n]+=a->phi[n]*imp;
        s->load[a->row]-=a->lift*a->force;
        contacts[a->row]+=a->force;
    }
    *counts=fmax(*counts,active);
    tip->v=v+mobility*total;
    tip->z+=dt*tip->v;
    trace[6+hand]+=s->flex*(tip->z-target)+dash*(tip->v-baseRate);
    return total;
}

static double advance_structure(State *s) {
    double dt=s->step, U=0.;
    memset(s->b,0,sizeof(s->b));
    memset(s->bv,0,sizeof(s->bv));
    for(int k=0;k<PLATE;k++) {
        PlateMode *p=&s->mode[k];
        double F=0.;
        for(int j=0;j<RANK;j++) F+=p->shape[j]*s->load[j];
        p->v+=dt*(F-p->w2*p->u-p->drag*p->v);
        p->u+=dt*p->v;
        U+=p->radiation*p->v;
        for(int j=0;j<RANK;j++) {
            s->b[j]+=p->shape[j]*p->u;
            s->bv[j]+=p->shape[j]*p->v;
        }
    }
    for(int i=0;i<WIRES;i++) {
        Strand *r=&s->wire[i];
        double b=s->b[r->row];
        for(int side=0;side<2;side++) {
            Span *p=&r->span[side];
            double strain=0.;
            for(int n=0;n<p->count;n++) {
                p->u[n]+=dt*p->v[n];
                double q=p->u[n]-p->C[n]*b;
                strain+=p->k2[n]*q*q;
            }
            p->elongation=.25*p->L*strain+.5*b*b/p->L;
        }
    }
    double pressure=1.204*(U-s->lastFlow)/(4.*PI*dt);
    s->lastFlow=U;
    return pressure;
}

int yang_run(State *s, int N, const double *ctrl, double *audio, double *t, double *out) {
    int steps=s->substeps*20;
    for(int tick=0;tick<N;tick++,ctrl+=9,t+=16,out+=5*RANK) {
        double rate[2]={(ctrl[11]-ctrl[2])*2400., (ctrl[15]-ctrl[6])*2400.};
        double *loads=out+3*RANK, *contacts=out+4*RANK;
        for(int k=0;k<20;k++) {
            double pressure=0.;
            for(int j=0;j<s->substeps;j++) {
                double u[9], f=(k*s->substeps+j+1.)/steps;
                for(int a=0;a<9;a++) u[a]=ctrl[a]+(ctrl[a+9]-ctrl[a])*f;
                s->mute=32.*u[8];
                if(predict(s)) return tick+1;
                for(int side=0;side<2;side++)
                    t[side]+=strike(s,side,u+side*4,rate[side],t+8+side,t,contacts);
                for(int a=0;a<RANK;a++) loads[a]+=s->load[a];
                pressure+=advance_structure(s);
            }
            *audio++=pressure/s->substeps;
        }
        for(int h=0;h<2;h++) {
            t[h]/=steps;
            t[2+h]=s->hammer[h].z;
            t[4+h]=s->hammer[h].v;
            t[6+h]/=steps;
            double d=t[2+h]-ctrl[11+h*4];
            t[10+h]=ctrl[12+h*4]>0.?.5*s->flex*d*d:0.;
        }
        int channel=0;
        for(int i=0;i<WIRES;i++) {
            Strand *r=&s->wire[i];
            for(int side=0;side<2;side++) {
                Span *p=&r->span[side];
                double d=p->sensorLift*s->b[r->row];
                for(int n=0;n<p->count;n++) d+=p->u[n]*p->sensor[n];
                out[side*RANK+r->row]+=d*s->invCount[r->row];
                if(!side && r->row==s->probe && channel<4) t[12+channel++]=d;
            }
        }
        for(int a=0;a<RANK;a++) {
            out[2*RANK+a]=s->b[a];
            loads[a]/=steps; contacts[a]/=steps;
        }
    }
    return 0;
}

void yang_pose(const State *s, double *out) {
    for(int i=0;i<WIRES;i++) {
        const Strand *r=&s->wire[i];
        double b=s->b[r->row];
        for(int side=0;side<2;side++) {
            const Span *p=&r->span[side];
            for(int j=0;j<NODES;j++) {
                double x=(double)j/(NODES-1), d=(1.-x)*b;
                for(int n=0;n<p->count;n++)
                    d+=(p->u[n]-p->C[n]*b)*sin(PI*(n+1)*x);
                *out++=d;
            }
        }
    }
}
