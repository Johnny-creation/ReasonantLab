/* Two deformable impact surfaces, acoustic modes, unilateral snare contacts
 * and geometrical stretching for a conical gong. No sampled source signal. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define PI 3.14159265358979323846
#define K 64
#define G 32
#define C 20
#define W 12
#define J 15
#define N 65
#define PATCHES 96
#define INPUTS 8
#define OUTPUTS 35
enum { SNARE, TIMPANI, GONG };

typedef struct {
    int n;
    double q[K],v[K],force[K],k[K],loss[K],drive[K],observer[K];
} Surface;
typedef struct {
    double top[K],lower[K],q,v,stiffness,loss;
} Pressure;
typedef struct {
    double q[J+2],v[J+2],phi[J][K],inv_mass,spring,area,load[J];
} Wire;
typedef struct { double x[3],v[3]; } Beater;
typedef struct {
    int kind,steps,count,cursor;
    double dt,radius,base_T,tension,actuator,lever_v,rise,stiffness;
    double mallet_mass,pad,rest,contact,bulk,cup_area,cup_mass,cup_k,cup_q,cup_v;
    double coupling,nonlinear,azimuth,grid[N*N*K],center[K],palm[K];
    double dr[PATCHES][G],da[PATCHES][G],stretch[PATCHES];
    Surface face,lower;
    Pressure pressure[C];
    Wire wire[W];
    Beater tool[2];
    double delay[100];
} Drum;

static double clip(double x,double lo,double hi) {return x<lo ? lo : x>hi ? hi : x;}
static double dot(const double *x,const double *y,int n) {
    double v=0.;
    for (int k=0;k<n;++k) v+=x[k]*y[k];
    return v;
}
static void add(double *x,const double *y,double multiplier,int n) {
    for (int k=0;k<n;++k) x[k]+=multiplier*y[k];
}
static void oscillator(double w,double rate,double dt,double *k,double *b) {
    double r=exp(-rate*dt),s=sin(.5*w*dt);
    *k=((1-r)*(1-r)+4*r*s*s)/dt;
    *b=r*r;
}
static void surface(Surface *s,int n,const double *cfg,double dt) {
    s->n=n;
    for (int k=0;k<n;++k) {
        oscillator(cfg[k],cfg[k+n],dt,&s->k[k],&s->loss[k]);
        s->drive[k]=s->k[k]/(cfg[k]*cfg[k]);
        s->observer[k]=cfg[k+2*n];
    }
}
static void sample(const Drum *d,double x,double y,double *out) {
    int n=d->face.n;
    double u=clip((x/d->radius+1.)*32.,0.,63.9999999);
    double v=clip((y/d->radius+1.)*32.,0.,63.9999999);
    int j=(int)u,k=(int)v;
    u-=j; v-=k;
    const double *row=d->grid+(N*k+j)*n;
    for (int i=0;i<n;++i)
        out[i]=(1.-v)*((1.-u)*row[i]+u*row[n+i])
              +v*((1.-u)*row[n*N+i]+u*row[n*(N+1)+i]);
}

size_t drum_bytes(void) {return sizeof(Drum);}
int drum_init(Drum *d,const double *cfg,const double *shape,const double *modes,
              const double *aux,const double *wires,const double *coupling) {
    memset(d,0,sizeof(*d));
    d->kind=(int)cfg[0]; d->steps=20*(int)cfg[1]; d->dt=1./(2400*d->steps);
    d->radius=cfg[2]; d->rest=cfg[3]; d->mallet_mass=cfg[4]; d->pad=cfg[5];
    d->stiffness=cfg[6]; d->base_T=cfg[7]; d->rise=cfg[8]; d->tension=d->base_T;
    d->bulk=cfg[9]; d->cup_area=cfg[10]; d->cup_mass=cfg[11]; d->cup_k=cfg[12];
    d->count=(int)cfg[13]; d->coupling=cfg[14]; d->nonlinear=cfg[15];
    if (d->count>C || d->steps<20 || d->kind<0 || d->kind>GONG) return 1;
    int n=d->kind==GONG ? G : K;
    memcpy(d->grid,shape,N*N*n*sizeof(double));
    surface(&d->face,n,modes,d->dt);
    if (d->kind==GONG) {
        for (int i=0;i<PATCHES;++i) {
            memcpy(d->dr[i],aux+i*G,G*sizeof(double));
            memcpy(d->da[i],aux+(PATCHES+i)*G,G*sizeof(double));
            d->stretch[i]=aux[2*PATCHES*G+i];
        }
    } else {
        for (int i=0;i<d->count;++i,aux+=2*K+1) {
            Pressure *a=d->pressure+i;
            oscillator(aux[0],i ? 12.+.011*aux[0] : 25.,d->dt,&a->stiffness,&a->loss);
            memcpy(a->top,aux+1,K*sizeof(double));
            memcpy(a->lower,aux+K+1,K*sizeof(double));
        }
        if (d->kind==SNARE) {
            surface(&d->lower,K,modes+3*K,d->dt);
            for (int i=0;i<W;++i) {
                Wire *s=d->wire+i;
                memcpy(s->phi,wires+i*J*K,sizeof(s->phi));
                double length=coupling[i]/(J+1);
                s->inv_mass=1./(coupling[2*W]*length);
                s->spring=coupling[W+i]/length;
            }
        }
    }
    sample(d,0.,0.,d->center);
    sample(d,.45*d->radius,-.35*d->radius,d->palm);
    return 0;
}

/* Local axes x,y in the strike plane, z positive into the instrument.
 * Both shanks drive an inertial tip. Contact only on the striking face. */
static void mallet(Drum *d,int index,const double *c,double alpha,double *out) {
    Beater *b=d->tool+index;
    Surface *s=&d->face;
    double total[3];
    for (int k=0;k<3;++k) {
        double goal=c[k]+alpha*(c[k+INPUTS]-c[k]);
        double drag=2.*sqrt(d->stiffness*d->mallet_mass)*.61;
        total[k]=d->stiffness*(goal-b->x[k])-drag*b->v[k];
        out[3*index+k]-=total[k]/d->steps;
    }
    double x=b->x[0]+(index ? .04 : -.04),y=b->x[1];
    if (b->x[2]>d->rest-.018 && x*x+y*y<d->radius*d->radius) {
        double phi[K],r=hypot(x,y);
        sample(d,x,y,phi);
        double profile=d->kind==GONG ? .038*pow(fmax(0.,(r-.08)/.086),1.12) : 0.;
        double compression=b->x[2]-d->rest-profile-dot(phi,s->q,s->n);
        if (compression>0.) {
            double closing=b->v[2]-dot(phi,s->v,s->n);
            double f=d->pad*compression*sqrt(compression)*fmax(0.,1.+.14*closing);
            total[2]-=f;
            add(s->force,phi,f,s->n);
            out[18+index]+=f/d->steps;
        }
    }
    for (int k=0;k<3;++k) {
        b->v[k]+=d->dt*total[k]/d->mallet_mass;
        b->x[k]+=d->dt*b->v[k];
    }
}

/* Galerkin acoustic potential = bulk/2 * (top volume - lower volume
 * - acoustic displacement)^2 for each normalized pressure mode. */
static void cavity(Drum *d,double *out) {
    double pressure=0.;
    for (int j=0;j<d->count;++j) {
        Pressure *a=d->pressure+j;
        double volume=dot(a->top,d->face.q,K);
        if (d->kind==SNARE) volume-=dot(a->lower,d->lower.q,K);
        else if (j==0) volume-=d->cup_area*d->cup_q;
        double compression=d->coupling*volume-a->q;
        double p=d->bulk*compression;
        a->v=a->loss*a->v+a->stiffness*compression;
        a->q+=d->dt*a->v;
        add(d->face.force,a->top,-p*d->coupling,K);
        if (d->kind==SNARE) add(d->lower.force,a->lower,p*d->coupling,K);
        if (j==0) pressure=p;
    }
    out[23]=pressure;
    if (d->kind==TIMPANI) {
        double force=pressure*d->cup_area*d->coupling-d->cup_k*d->cup_q-92.*d->cup_v;
        d->cup_v+=d->dt*force/d->cup_mass;
        d->cup_q+=d->dt*d->cup_v;
    }
}

/* Pointwise contact along 12 independently compliant snare strands.
 * Effective point masses and the wire-side spring prevent chatter when
 * a strand and the lower membrane meet at high relative velocity. */
static double snares(Drum *d,double *out) {
    double impulse=0.,gap=.007*(1.-d->actuator);
    double activity=0.;
    for (int i=0;i<W;++i) {
        Wire *s=d->wire+i;
        for (int j=1;j<=J;++j) {
            const double *p=s->phi[j-1];
            double compression=dot(p,d->lower.q,K)-s->q[j]-gap;
            double f=0.;
            if (compression>0.) {
                double v=dot(p,d->lower.v,K)-s->v[j];
                double tangent=2.6e6*sqrt(compression);
                double inv_mass=s->inv_mass+dot(p,p,K);
                f=fmax(0.,compression*tangent+.042*v)/(1.+d->dt*inv_mass*(.042+d->dt*tangent));
                add(d->lower.force,p,-f,K);
                if (f>1.e-5 && s->load[j-1]<=1.e-5) out[25]+=1.;
                impulse+=f;
            }
            s->load[j-1]=f;
            double restoring=s->spring*(s->q[j+1]-2.*s->q[j]+s->q[j-1]);
            s->v[j]+=d->dt*((f+restoring)*s->inv_mass-24.*s->v[j]);
            activity+=s->v[j]*s->v[j]/s->inv_mass;
        }
        for (int j=1;j<=J;++j) s->q[j]+=d->dt*s->v[j];
    }
    out[24]+=impulse/d->steps;
    out[26]=.5*activity;
    return impulse;
}

/* Central-land von Karman stretching. In-plane relaxation is represented
 * by the effective area weights. The same energy gradient couples modes. */
static void stretch(Drum *d,double *out) {
    if (d->nonlinear==0.) return;
    double strain_energy=0.;
    for (int k=0;k<PATCHES;++k) {
        double x=dot(d->dr[k],d->face.q,G);
        double y=dot(d->da[k],d->face.q,G);
        double strain=x*x+y*y;
        double factor=d->nonlinear*d->stretch[k]*strain;
        strain_energy+=.25*factor*strain;
        add(d->face.force,d->dr[k],-factor*x,G);
        add(d->face.force,d->da[k],-factor*y,G);
    }
    out[27]=strain_energy;
}

static double vibrate(Surface *s,double scale,double dt) {
    double radiation=0.;
    for (int k=0;k<s->n;++k) {
        double dv=(s->loss[k]-1.)*s->v[k]-scale*s->k[k]*s->q[k]+s->drive[k]*s->force[k];
        s->v[k]+=dv; s->q[k]+=dt*s->v[k];
        s->force[k]=0.;
        radiation+=s->observer[k]*dv;
    }
    return radiation/dt;
}

int drum_run(Drum *d,int ticks,const double *c,double *audio,double *out) {
    for (int tick=0;tick<ticks;++tick,c+=INPUTS,out+=OUTPUTS) {
        for (int step=0;step<d->steps;++step) {
            double a=(step+1.)/d->steps;
            double lever=c[6]+a*(c[6+INPUTS]-c[6]);
            double mute=c[7]+a*(c[7+INPUTS]-c[7]);
            double response=d->kind==TIMPANI ? 62. : 380.;
            d->lever_v+=d->dt*(response*response*(lever-d->actuator)-2.*response*d->lever_v);
            d->actuator+=d->dt*d->lever_v;
            d->actuator=clip(d->actuator,0.,1.);
            d->tension=d->base_T+d->rise*d->actuator;
            mallet(d,0,c,a,out);
            mallet(d,1,c+3,a,out);
            if (d->kind!=GONG) cavity(d,out);
            if (d->kind==SNARE) snares(d,out);
            if (d->kind==GONG) stretch(d,out);
            if (mute>0.) {
                double drag=-mute*10.*dot(d->palm,d->face.v,d->face.n);
                add(d->face.force,d->palm,drag,d->face.n);
                out[28]+=drag/d->steps;
            }
            double p=vibrate(&d->face,d->tension/d->base_T,d->dt);
            if (d->kind==SNARE) p-=.58*vibrate(&d->lower,1.,d->dt);
            if (d->kind==GONG) p=-p;
            d->delay[d->cursor]+=p*(20./d->steps);
            if ((step+1)%(d->steps/20)==0) {
                d->cursor=(d->cursor+1)%98;
                *audio++=d->delay[d->cursor];
                d->delay[d->cursor]=0.;
            }
        }
        for (int j=0;j<2;++j) {
            for (int k=0;k<3;++k) {
                out[6+j*3+k]=d->tool[j].x[k];
                out[12+j*3+k]=d->tool[j].v[k];
            }
            out[6+j*3]+=(j ? .04 : -.04);
        }
        out[20]=dot(d->center,d->face.q,d->face.n);
        out[21]=dot(d->palm,d->face.q,d->face.n);
        out[22]=d->kind==SNARE ? dot(d->center,d->lower.q,K) : d->cup_q;
        out[29]=d->actuator;
        out[30]=d->kind==GONG ? 0. : d->tension;
        out[31]=.5*dot(d->face.v,d->face.v,d->face.n);
        out[32]=.5*dot(d->lower.v,d->lower.v,d->lower.n);
        out[33]=.5*d->cup_mass*d->cup_v*d->cup_v;
        out[34]=d->cup_q;
        if (!(out[31]<20. && out[32]<20. && fabs(out[20])<.05)) return tick+1;
    }
    return 0;
}

void drum_read(const Drum *d,double *face,double *lower,double *wire) {
    memcpy(face,d->face.q,d->face.n*sizeof(double));
    memcpy(lower,d->lower.q,d->lower.n*sizeof(double));
    for (int k=0;k<W;++k) memcpy(wire+k*(J+2),d->wire[k].q,(J+2)*sizeof(double));
}
