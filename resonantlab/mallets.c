/* Persistent percussion solvers, SI units, independent instances. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define PI 3.14159265358979323846
#define BARS 52
#define FLEX 10
#define AIR 3
#define POINTS 97
#define SHELL 32
#define GRAINS 37
#define DENSITY 1.204
#define SPEED 343.

typedef struct { double x,y,z; } Vec;
static Vec add(Vec a,Vec b) {return (Vec){a.x+b.x,a.y+b.y,a.z+b.z};}
static Vec sub(Vec a,Vec b) {return (Vec){a.x-b.x,a.y-b.y,a.z-b.z};}
static Vec mul(Vec a,double k) {return (Vec){a.x*k,a.y*k,a.z*k};}
static double dot(Vec a,Vec b) {return a.x*b.x+a.y*b.y+a.z*b.z;}
static double norm(Vec a) {return sqrt(dot(a,a));}
static void put(double *out, Vec v) {out[0]=v.x; out[1]=v.y; out[2]=v.z;}
static double clip(double x,double a,double b) {return x<a ? a : x>b ? b : x;}
static Vec interpolate(const double *k,int stride,double f) {
    return (Vec){k[0]+f*(k[stride]-k[0]),k[1]+f*(k[stride+1]-k[1]),
                 k[2]+f*(k[stride+2]-k[2])};
}
typedef struct { double q,v,restore,loss,force; } Mode;
static void init(Mode *s,double w,double decay,double dt) {
    double r=exp(-decay*dt);
    s->restore=((1-r)*(1-r)+4*r*sin(.5*w*dt)*sin(.5*w*dt))/dt;
    s->loss=r*r;
    s->force=s->restore/(w*w);
}
static double increment(const Mode *s) { return (s->loss-1.)*s->v-s->restore*s->q; }
static void advance(Mode *s,double delta,double dt) {s->v+=delta; s->q+=dt*s->v;}

typedef struct {
    Vec center;
    double length,width,area,transfer,pipe_pressure;
    double shape[FLEX][POINTS], radiation[FLEX], generalized[FLEX];
    int count;
    Mode solid[FLEX], air[AIR];
    double tube_port,inv;
} Bar;
typedef struct { Vec x,v; } Point;
typedef struct {
    Point tips[2];
    Bar bars[BARS];
    double dt,radius,mass,felt;
    int steps,cursor;
    double delay[128];
} Marimba;

size_t marimba_bytes(void) { return sizeof(Marimba); }
void marimba_init(Marimba *p,const double *data,const double *options) {
    memset(p,0,sizeof(*p));
    p->steps=20*(int)options[0]; p->dt=1./(2400*p->steps);
    p->radius=.0165; p->mass=.023; p->felt=options[1];
    p->tips[0].x=(Vec){-.09,-.13,.995}; p->tips[1].x=(Vec){.09,-.13,.995};
    for (int n=0;n<BARS;++n,data+=8+3*FLEX+FLEX*POINTS) {
        Bar *b=p->bars+n;
        b->center=(Vec){data[0],data[1],data[2]};
        b->length=data[3]; b->width=data[4];
        double radius=data[5],effective=data[6]*options[2]+.61*radius;
        b->transfer=data[7]*options[3];
        b->area=PI*radius*radius;
        b->tube_port=sqrt(2./(DENSITY*b->area*effective));
        b->pipe_pressure=b->area/hypot(.72,.31)*b->tube_port;
        double norm=0.;
        for (int j=0;j<FLEX;++j) {
            if (data[8+j] > 2.*PI*15200.) break;
            b->count++;
            init(&b->solid[j],data[8+j],data[8+FLEX+j],p->dt);
            b->radiation[j]=data[8+2*FLEX+j];
            memcpy(b->shape[j],data+8+3*FLEX+j*POINTS,POINTS*sizeof(double));
            norm+=b->shape[j][POINTS/2]*b->shape[j][POINTS/2];
        }
        for (int j=0;j<AIR;++j) {
            double w=(2*j+1)*PI*SPEED/(2.*effective);
            init(&b->air[j],w,3.+w/(66.-j*12.),p->dt);
        }
        /* Schur complement of reciprocal mouth/bar added mass. */
        b->inv=1./(1.-b->transfer*b->transfer*norm*AIR*b->tube_port*b->tube_port);
    }
}

/* Both finite-radius heads are free to rebound. The user drives the unloaded
 * equilibrium position of the elastic shank, not a prescribed hammer force. */
static void hit(Marimba *p, int index, Vec goal, double *reaction, double *impact) {
    Point *tip=&p->tips[index];
    Vec origin={(index ? .09 : -.09),-.13,.995};
    goal.z=-goal.z;
    goal=add(origin,goal);
    Vec drive=sub(mul(sub(goal,tip->x),1480.),mul(tip->v,6.7));
    reaction[0]-=drive.x/p->steps;
    reaction[1]-=drive.y/p->steps;
    reaction[2]-=drive.z/p->steps;
    Vec total=drive;
    if (tip->x.z<.953) {
        for (int i=0;i<BARS;++i) {
            Bar *b=&p->bars[i];
            Vec d=sub(tip->x,b->center);
            if (fabs(d.x)>.5*b->width+p->radius || fabs(d.y)>.5*b->length+p->radius)
                continue;
            double y=clip(d.y/b->length+.5,0.,1.)*(POINTS-1);
            int j=(int)fmin(y,POINTS-2);
            double alpha=y-j, shape[FLEX],speed=0.;
            d.x-=clip(d.x,-.5*b->width,.5*b->width);
            d.y-=clip(d.y,-.5*b->length,.5*b->length);
            for (int k=0;k<b->count;++k) {
                shape[k]=(1.-alpha)*b->shape[k][j]+alpha*b->shape[k][j+1];
                d.z-=shape[k]*b->solid[k].q;
                speed+=shape[k]*b->solid[k].v;
            }
            /* For an embedded tip inside the prism the outward normal is
             * the top normal, avoiding a spurious downward-directed force. */
            double distance=norm(d);
            if (d.z<=0. && d.x==0. && d.y==0.) distance=d.z;
            if (distance>=p->radius) continue;
            Vec normal=distance<1.e-10 ? (Vec){0,0,1} : mul(d,1./distance);
            double depth=p->radius-distance;
            double closing=speed*normal.z-dot(normal,tip->v);
            double force=p->felt*depth*sqrt(depth)*fmax(0.,1.+.13*closing);
            total=add(total,mul(normal,force));
            impact[i]+=force/p->steps;
            for (int k=0;k<b->count;++k)
                b->generalized[k]-=shape[k]*force*normal.z;
        }
    }
    tip->v=add(tip->v,mul(total,p->dt/p->mass));
    tip->x=add(tip->x,mul(tip->v,p->dt));
}

static double resonator(Bar *b,double dt) {
    double df[FLEX],da[AIR],U=0.,V=0.,S=0.;
    for (int k=0;k<b->count;++k) {
        Mode *m=b->solid+k;
        df[k]=increment(m)+m->force*b->generalized[k];
        b->generalized[k]=0.;
        double u=b->shape[k][POINTS/2];
        U+=df[k]*u; S+=u*u;
    }
    for (int k=0;k<AIR;++k) {
        da[k]=increment(&b->air[k]);
        V+=da[k]*b->tube_port;
    }
    double transfer=b->transfer;
    double pipe_correction=(-transfer*U+transfer*transfer*S*V)*b->inv;
    double beam_correction=-transfer*(V+AIR*b->tube_port*b->tube_port*pipe_correction);
    double pressure=0.;
    for (int k=0;k<b->count;++k) {
        double delta=df[k]+beam_correction*b->shape[k][POINTS/2];
        advance(&b->solid[k],delta,dt);
        pressure+=b->radiation[k]*delta;
    }
    for (int k=0;k<AIR;++k) {
        double delta=da[k]+pipe_correction*b->tube_port;
        advance(&b->air[k],delta,dt);
        pressure+=b->pipe_pressure*delta;
    }
    return pressure*DENSITY/(2.*PI*dt);
}

int marimba_run(Marimba *p, int n, const double *ctrl, double *audio, double *out) {
    for (int tick=0;tick<n;++tick,ctrl+=6,out+=18+3*BARS) {
        double *impact=out+18+2*BARS;
        for (int step=0;step<p->steps;++step) {
            for (int j=0;j<2;++j)
                hit(p,j,interpolate(ctrl+3*j,6,(step+1.)/p->steps),out+3*j,impact);
            double pressure=0.;
            for (int i=0;i<BARS;++i) pressure+=resonator(&p->bars[i],p->dt);
            p->delay[p->cursor]+=pressure*(20./p->steps);
            if ((step+1)%(p->steps/20)==0) {
                p->cursor=(p->cursor+1)%110;
                *audio++=p->delay[p->cursor]; p->delay[p->cursor]=0.;
            }
        }
        for (int j=0;j<2;++j) {
            put(out+6+3*j,p->tips[j].x); put(out+12+3*j,p->tips[j].v);
            if (!(norm(p->tips[j].v)<45.)) return tick+1;
        }
        for (int i=0;i<BARS;++i) {
            Bar *b=p->bars+i;
            for (int k=0;k<b->count;++k)
                out[18+i]+=b->shape[k][POINTS/2]*b->solid[k].q;
            for (int k=0;k<AIR;++k)
                out[18+BARS+i]+=b->tube_port*b->air[k].q;
        }
    }
    return 0;
}

/* Rattle: translating elastic spherical shell, Coulomb contacts and gravity.
 * No random process, collision density or burst timing is specified. */
typedef struct {
    int l,m,sine;
    double normal,observer,radial,previous_v;
    Mode mode;
} ShellMode;
typedef struct {
    int steps,active,count,cursor;
    double dt,radius,grain,mass,r,gravity,wall_e,friction;
    double delay[80];
    Point handle,grain_state[GRAINS];
    ShellMode shell[SHELL];
} Maraca;

size_t maracas_bytes(void) { return sizeof(Maraca); }

/* Real spherical harmonic traces on a unit sphere. Complex powers handle
 * poles without azimuth singularities. */
static void harmonics(const Maraca *p,Vec n,double *phi) {
    double leg[6][6]={{0.}}, x[6]={1.}, y[6]={0.};
    leg[0][0]=1.;
    for (int m=1;m<=5;++m) {
        leg[m][m]=-(2*m-1)*leg[m-1][m-1];
        x[m]=n.x*x[m-1]-n.y*y[m-1];
        y[m]=n.x*y[m-1]+n.y*x[m-1];
    }
    for (int m=0;m<5;++m) {
        leg[m+1][m]=(2*m+1)*n.z*leg[m][m];
        for (int j=m+2;j<=5;++j)
            leg[j][m]=((2*j-1)*n.z*leg[j-1][m]-(j+m-1)*leg[j-2][m])/(j-m);
    }
    for (int k=0;k<SHELL;++k) {
        const ShellMode *s=&p->shell[k];
        phi[k]=s->normal*leg[s->l][s->m]*(s->sine ? y[s->m] : x[s->m]);
    }
}

int maracas_init(Maraca *p,const double *data,const double *modes,
                 const double *initial,const double *options) {
    memset(p,0,sizeof(*p));
    p->steps=20*(int)options[0]; p->dt=1./(2400*p->steps);
    p->radius=data[0]; p->mass=data[1]; p->r=data[2]; p->grain=data[3];
    p->gravity=options[1]; p->wall_e=options[2]; p->count=(int)options[3];
    p->friction=.49;
    for (int j=0;j<p->count;++j)
        p->grain_state[j].x=(Vec){initial[j*3],initial[j*3+1],initial[j*3+2]};
    for (int k=0;k<SHELL;++k,modes+=5) {
        ShellMode *s=&p->shell[k];
        s->l=(int)modes[0]; s->m=(int)modes[1]; s->sine=(int)modes[2];
        if (s->l<2 || s->l>5 || s->m<0 || s->m>s->l) return 1;
        s->normal=modes[4];
        init(&s->mode,modes[3],.027*modes[3],p->dt);
    }
    double phi[SHELL];
    Vec mic={.34,-.58,.74};
    harmonics(p,mul(mic,1./norm(mic)),phi);
    for (int k=0;k<SHELL;++k) {
        p->shell[k].radial=phi[k];
        p->shell[k].observer=phi[k]*DENSITY*p->radius*p->radius/(.53*(2*p->shell[k].l+1));
    }
    return 0;
}

static Vec friction(Vec relative,Vec normal,double limit,double mass) {
    Vec tangent=sub(relative,mul(normal,dot(normal,relative)));
    double speed=norm(tangent);
    return speed>1.e-13 ? mul(tangent,fmin(mass,limit/speed)) : (Vec){0.,0.,0.};
}

static void collide_grains(Maraca *p,double *events) {
    double diam=2.*p->r;
    for (int i=0;i<p->count;++i) {
        Point *a=p->grain_state+i;
        for (int j=0;j<i;++j) {
            Point *b=p->grain_state+j;
            Vec ab=sub(b->x,a->x);
            double d2=dot(ab,ab);
            if (d2>=diam*diam || d2<1.e-25) continue;
            double d=sqrt(d2);
            Vec normal=mul(ab,1./d),relative=sub(a->v,b->v);
            Vec corr=mul(normal,.5*(diam-d));
            a->x=sub(a->x,corr); b->x=add(b->x,corr);
            double approach=dot(relative,normal);
            if (approach<=0.) continue;
            if (approach>.018) *events+=1.;
            double impulse=.5*p->grain*approach*(approach>.018 ? 1.46 : 1.);
            Vec momentum=add(mul(normal,impulse),
                             friction(relative,normal,.28*impulse,.5*p->grain));
            a->v=sub(a->v,mul(momentum,1./p->grain));
            b->v=add(b->v,mul(momentum,1./p->grain));
        }
    }
}

static void collide_shell(Maraca *p,double *out) {
    double inside=p->radius-p->r;
    for (int i=0;i<p->count;++i) {
        Point *g=&p->grain_state[i];
        Vec delta=sub(g->x,p->handle.x);
        double d2=dot(delta,delta);
        if (d2<inside*inside) continue;
        Vec normal=mul(delta,1./sqrt(d2));
        g->x=add(p->handle.x,mul(normal,inside));
        double phi[SHELL],iv=1./p->mass+1./p->grain;
        harmonics(p,normal,phi);
        Vec relative=sub(g->v,p->handle.v);
        double closing=dot(relative,normal);
        for (int k=0;k<SHELL;++k) {
            closing-=phi[k]*p->shell[k].mode.v;
            iv+=phi[k]*phi[k];
        }
        if (closing<=0.) continue;
        int energetic=closing>.018;
        double impulse=(1.+(energetic ? p->wall_e : 0.))*closing/iv;
        Vec momentum=add(mul(normal,impulse),
                         friction(relative,normal,p->friction*impulse,
                                  1./(1./p->mass+1./p->grain)));
        g->v=sub(g->v,mul(momentum,1./p->grain));
        p->handle.v=add(p->handle.v,mul(momentum,1./p->mass));
        for (int k=0;k<SHELL;++k)
            p->shell[k].mode.v+=phi[k]*impulse;
        out[0]+=energetic;
        out[2]+=impulse;
        out[3]=fmax(out[3],closing);
    }
}

int maracas_run(Maraca *p,int n,const double *ctrl,double *audio,double *out) {
    for (int tick=0;tick<n;++tick,ctrl+=3,out+=17) {
        for (int step=0;step<p->steps;++step) {
            Vec goal=interpolate(ctrl,3,(step+1.)/p->steps);
            if (dot(goal,goal)>0.) p->active=1;
            if (!p->active) {
                if ((step+1)%(p->steps/20)==0) *audio++=0.;
                continue;
            }
            /* Grip force is tared at rest (weight is balanced at the hand). */
            Vec force=sub(mul(sub(goal,p->handle.x),5600.),mul(p->handle.v,37.));
            out[0]-=force.x/p->steps; out[1]-=force.y/p->steps; out[2]-=force.z/p->steps;
            force.z+=p->count*p->grain*p->gravity;
            p->handle.v=add(p->handle.v,mul(force,p->dt/p->mass));
            p->handle.x=add(p->handle.x,mul(p->handle.v,p->dt));
            for (int i=0;i<p->count;++i) {
                Point *g=p->grain_state+i;
                g->v.z-=p->gravity*p->dt;
                g->x=add(g->x,mul(g->v,p->dt));
            }
            for (int k=0;k<SHELL;++k) {
                ShellMode *s=p->shell+k;
                s->previous_v=s->mode.v;
                s->mode.v+=increment(&s->mode);
            }
            collide_grains(p,out+10);
            collide_shell(p,out+9);
            double sample=0.;
            for (int k=0;k<SHELL;++k) {
                ShellMode *s=p->shell+k;
                s->mode.q+=p->dt*s->mode.v;
                sample+=s->observer*(s->mode.v-s->previous_v);
            }
            p->delay[p->cursor]+=sample*48000.;
            if ((step+1)%(p->steps/20)==0) {
                p->cursor=(p->cursor+1)%75;
                *audio++=p->delay[p->cursor]; p->delay[p->cursor]=0.;
            }
        }
        put(out+3,p->handle.x); put(out+6,p->handle.v);
        for (int i=0;i<p->count;++i) {
            Point *g=p->grain_state+i;
            out[13]+=.5*p->grain*dot(g->v,g->v);
            out[14]=fmax(out[14],norm(sub(g->x,p->handle.x))+p->r);
        }
        for (int k=0;k<SHELL;++k) {
            ShellMode *s=p->shell+k;
            out[15]+=s->mode.q*s->radial;
            out[16]+=.5*s->mode.v*s->mode.v;
        }
        if (!(norm(p->handle.v)<60.)) return tick+1;
    }
    return 0;
}

void maracas_read(const Maraca *p,double *positions,double *velocities) {
    for (int i=0;i<p->count;++i) {
        put(positions+i*3,p->grain_state[i].x);
        put(velocities+i*3,p->grain_state[i].v);
    }
}

void marimba_read(const Marimba *p,double *bars,double *pipes) {
    for (int i=0;i<BARS;++i) {
        for (int k=0;k<FLEX;++k) bars[i*FLEX+k]=p->bars[i].solid[k].q;
        for (int k=0;k<AIR;++k) pipes[i*AIR+k]=p->bars[i].air[k].q;
    }
}
