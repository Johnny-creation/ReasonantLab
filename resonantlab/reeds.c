/* Pressurised valve instruments. SI units, passive bidirectional waveguides,
 * physical branch loads and a common implicit pressure/flow termination. */
#include <math.h>
#include <stddef.h>
#include <string.h>

#define PI 3.14159265358979323846
#define MAX_ROWS 140
#define MAX_HOLES 32
#define MAX_CONTROLS 35
#define RING 1024
#define TRACKS 15

typedef struct { double history[RING], ap, low[4], extension[4][4]; } Wave;
typedef struct { Wave right,left; int delay; double gain[5],allpass; } Line;
typedef struct {
    Line straight,loop;
    double Y, base, short_mix, long_mix, return_left, return_right;
    int path;
} Cell;

typedef struct {
    double mass,Z,q, radius, fraction, scale, last_flow;
    int delay;
} Outlet;

typedef struct {
    Outlet radiation;
    int plane;
    double area,Z0,Z1,Zc,R,q,qo,p,opening,speed;
    double m,source,conductance,zout,g,b;
} Vent;

typedef struct {
    double displacement,velocity,area,k,h,mass;
    double a,b; /* midpoint velocity is affine in the pressure drop */
} Leaf;

typedef struct {
    int n,holes,columns,head,started,blades,outward;
    double fs,rho,c,gap,width,stiffness,omega,decay,recovery,throat,feedback,loss_scale;
    double lp[4], past[RING], mic[4], prev;
    double valve[3], travel[3];
    double gap_now, flow, jet, inlet, pressure, contact;
    double work,heat,impact,cavity_p,cavity_g;
    Leaf leaf[2];
    Cell cells[MAX_ROWS];
    Vent vent[MAX_HOLES];
    Outlet bell;
} Instrument;

size_t pipe_size(void) { return sizeof(Instrument); }
static inline double sq(double x) { return x*x; }
static inline double upper(double x,double y) { return x<y?x:y; }
static inline double lower(double x,double y) { return x>y?x:y; }
static inline double unit(double x) { return upper(1,lower(0,x)); }

static int init_line(const Instrument *w, Line *l, double length, double radius) {
    double delay=length*w->fs/w->c;
    if (delay<1 || delay>RING-2) return 1;
    l->delay=(int)delay;
    double f=delay-l->delay;
    l->allpass=(1-f)/(1+f);
    /* Four passive relaxation sections approximate the complex sqrt(f)
     * thermoviscous term in a circular tube. */
    static const double weight[5]={4.86712709,10.60018583,18.55339583,40.69656786,302.21180529};
    double loss=w->loss_scale*length*(1+.4/sqrt(.71))*sqrt(PI*1.51e-5)/(w->c*radius);
    double total=0;
    for (int j=0;j<5;j++) total+=(l->gain[j]=loss*weight[j]);
    return total>.98;
}

static void outlet(Instrument *w, Outlet *o,double r,double end,double distance) {
    double area=PI*r*r;
    o->mass=w->rho*r*end/area;
    double R=4*end*end*w->rho*w->c/area;
    o->Z=1/(1/R+.5/(w->fs*o->mass));
    o->radius=r;
    double steps=distance*w->fs/w->c;
    o->delay=(int)steps;
    o->fraction=steps-o->delay;
    o->scale=w->rho/(4*PI*distance);
}

int pipe_init(Instrument *w,const double *config,int n,const double *tube,
              int holes,const double *ports) {
    memset(w,0,sizeof *w);
    w->n=n; w->holes=holes;
    w->fs=config[0]; w->rho=config[1]; w->c=config[2];
    w->cavity_g=2*w->fs*config[16]/(w->rho*sq(w->c));
    w->columns=(int)config[3]; w->blades=(int)config[4]; w->gap=config[5];
    w->width=config[6]; w->stiffness=config[8]; w->omega=2*PI*config[9];
    w->decay=config[10]; w->recovery=config[11]; w->throat=config[12];
    w->outward=(int)config[13]; w->feedback=config[14]; w->loss_scale=config[15];
    if (n<3 || n>MAX_ROWS || holes>MAX_HOLES || w->columns>MAX_CONTROLS ||
        w->columns!=(w->outward?(w->columns==5?5:6):holes+3) || w->blades<1 || w->blades>2) return 1;
    for (int j=0;j<w->blades;j++) {
        Leaf *a=&w->leaf[j];
        a->area=config[7];
        a->k=w->blades*w->stiffness*a->area/w->gap;
        a->mass=a->k/sq(w->omega*(j?1.035:1.));
        a->h=a->mass*w->decay;
    }
    const double pole[4]={120,700,3200,30000};
    for (int i=0;i<4;i++) w->lp[i]=PI*pole[i]/(w->fs+PI*pole[i]);
    for (int i=0;i<n-1;i++) {
        Cell *p=&w->cells[i];
        const double *t=tube+i*5;
        double length=t[5]-t[0]+.5*(t[4]+t[9]);
        double radius=sqrt(t[1]*t[6]);
        p->Y=PI*radius*radius/(w->rho*w->c);
        p->path=(int)t[2];
        p->base=length*w->fs/w->c;
        if (init_line(w,&p->straight,length,radius)) return 2;
        if (p->path<0 && p->base+1.24*w->fs/w->c>RING-2) return 3;
        if (p->path>0 && (p->path>3 || init_line(w,&p->loop,length+t[3],radius))) return 3;
    }
    double end=tube[5*(n-1)];
    for (int i=0;i<holes;i++) {
        Vent *v=&w->vent[i];
        const double *p=ports+6*i;
        double r=p[1],h=p[2],zi=p[3];
        v->plane=(int)p[0];
        if (v->plane<=0 || v->plane>=n-1) return 4;
        v->area=PI*r*r;
        v->Z0=2*w->fs*w->rho*(.5*h+zi)/v->area;
        v->Z1=w->fs*w->rho*h/v->area;
        v->Zc=.5*w->rho*sq(w->c)/(w->fs*v->area*h);
        v->R=.002*w->rho*w->c/v->area;
        outlet(w,&v->radiation,r,p[5],hypot(end-p[4],1.));
        if (v->radiation.delay>=RING-1) return 5;
    }
    outlet(w,&w->bell,tube[5*(n-1)+1],.6133,1.);
    return 0;
}

static inline double absorption(const Instrument *w,const Line *l,double x,
                                double *memory,double fraction) {
    double y=x*(1-fraction*l->gain[0]);
    for (int i=0;i<4;i++) {
        double u=memory[i]+w->lp[i]*(x-memory[i]);
        memory[i]=2*u-memory[i];
        y+=fraction*l->gain[i+1]*(u-x);
    }
    return y;
}

static inline double incoming(const Instrument *w, const Line *l, Wave *a, double slide) {
    double x;
    if (slide>0) {
        /* A sliding cylindrical section is read at the actual fractional
         * travelling time, including both parallel legs of the slide. */
        int k=(int)slide;
        double f=slide-k;
        x=(1-f)*a->history[(w->head-k)&(RING-1)]
            +f*a->history[(w->head-k-1)&(RING-1)];
    } else {
        double v=a->history[(w->head-l->delay)&(RING-1)];
        x=l->allpass*v+a->ap;
        a->ap=v-l->allpass*x;
    }
    double y=absorption(w,l,x,a->low,1.);
    if (slide>0.) {
        /* The moving part must also contribute loss. Four short filters
         * keep each relaxation section passive at maximum extension. */
        double base=l->delay+(1-l->allpass)/(1+l->allpass);
        double fraction=.25*(slide-base)/base;
        for (int j=0;j<4;j++) y=absorption(w,l,y,a->extension[j],fraction);
    }
    return y;
}

static inline void read_pipe(const Instrument *w, Cell *s,double *a,double *b) {
    double delay=s->path<0 ? s->base+w->valve[0]*.002*w->fs/w->c : 0.;
    double left=incoming(w,&s->straight,&s->straight.left,delay);
    double right=incoming(w,&s->straight,&s->straight.right,delay);
    if (s->path>0) {
        /* Orthogonal change of basis at each piston. The blocked column
         * reflects inside the bypass rather than being deleted or reset. */
        double l=incoming(w,&s->loop,&s->loop.left,0);
        double r=incoming(w,&s->loop,&s->loop.right,0);
        double si=sin(.5*PI*w->valve[s->path-1]);
        double co=sqrt(lower(0.,1-si*si));
        s->short_mix=co; s->long_mix=si;
        s->return_left=co*l-si*left; s->return_right=co*r-si*right;
        left=co*left+si*l; right=co*right+si*r;
    }
    *a=left; *b=right;
}

static inline void push_left(const Instrument *w,Cell *s,double x) {
    if (s->path>0) {
        s->loop.left.history[w->head]=s->long_mix*x+s->short_mix*s->return_right;
        x=s->short_mix*x-s->long_mix*s->return_right;
    }
    s->straight.left.history[w->head]=x;
}

static inline void push_right(const Instrument *w,Cell *s,double x) {
    if (s->path>0) {
        s->loop.right.history[w->head]=s->long_mix*x+s->short_mix*s->return_left;
        x=s->short_mix*x-s->long_mix*s->return_left;
    }
    s->straight.right.history[w->head]=x;
}

static inline void emit(Instrument *w,Outlet *o,double flow,double exposed) {
    double p=o->Z*(flow-o->q);
    o->q+=p/(w->fs*o->mass);
    int i=(w->head+o->delay)&(RING-1);
    o->last_flow=exposed;
    w->past[i]+=o->scale*exposed*(1-o->fraction);
    w->past[(i+1)&(RING-1)]+=o->scale*exposed*o->fraction;
}

static inline double mic(Instrument *w) {
    double now=w->past[w->head];
    w->past[w->head]=0;
    double y=w->fs*(now-w->prev);
    w->prev=now;
    double g=PI*18500/(w->fs+PI*18500);
    for (int i=0;i<4;i++) {
        y=w->mic[i]+g*(y-w->mic[i]);
        w->mic[i]=2*y-w->mic[i];
    }
    w->head=(w->head+1)&(RING-1);
    return y;
}

/* Each tone hole is a T branch with two series air masses and a shunt
 * compliance. Multiple co-planar holes combine as Norton admittances. */
static inline void load_vent(const Instrument *w,Vent *v,double action,double leak,int linear) {
    if (!w->started) v->opening=action;
    double h=2*PI*135/w->fs;
    v->speed+=h*(action-v->opening-1.86*v->speed);
    v->opening+=h*v->speed;
    double beta=upper(1,leak*1e-6/v->area);
    v->m=sqrt(unit(v->opening)*(1-beta)+beta);
    /* Quasi-steady vortex losses at the key gap, linearized around the
     * last outward speed. Particularly important for the register vent. */
    double jet=linear ? 0 : .5*w->rho*fabs(v->qo)/sq(.66*v->area);
    v->zout=v->Z1+v->R+v->radiation.Z+jet;
    v->source=(v->Z1*v->qo+v->radiation.Z*v->radiation.q)/v->zout;
    double G=sq(v->m)/v->zout;
    double Z=v->Zc/(1+v->Zc*G);
    double P=(v->p-v->Zc*v->m*v->source)/(1+v->Zc*G);
    v->g=1/(v->Z0+Z);
    v->b=(v->Z0*v->q-P)*v->g;
}

static inline void update_vent(Instrument *w,Vent *v,double p) {
    double q=v->g*p+v->b;
    double pc=p-v->Z0*(q-v->q);
    double qo=v->source+v->m*pc/v->zout;
    v->q=2*q-v->q; v->p=2*pc-v->p; v->qo=2*qo-v->qo;
    emit(w,&v->radiation,qo,v->m*qo);
}

static inline double mech(const Instrument *w) {
    double energy=0;
    for (int i=0;i<w->blades;i++) {
        const Leaf *a=&w->leaf[i];
        energy+=.5*(a->k*sq(a->displacement)+a->mass*sq(a->velocity));
    }
    return energy;
}

/* Solve L dp + G sign(dp) sqrt(|dp|) = B without subtractive cancellation. */
static double difference(double L,double G,double B) {
    if (B==0) return 0;
    double y=2*B/(G+sqrt(G*G+4*L*fabs(B)));
    return y*fabs(y);
}

static double drive(Instrument *w,double incoming_wave,const double *u) {
    double dt=1/w->fs, Z=1/w->cells[0].Y;
    double sign=w->outward?1.:-1.;
    double lip=w->outward?0:u[1]/w->blades;
    double relaxed=w->outward?u[2]*.001:w->gap;
    double tension=w->outward?lower(.15,u[1]):1.;
    double start=mech(w),tension_work=0;
    double Y=w->cells[0].Y;
    Z=1/(Y+w->cavity_g);
    double back=(2*incoming_wave*Y+w->cavity_g*w->cavity_p)*Z;
    double av=0,bv=0,x0=0;
    for (int j=0;j<w->blades;j++) {
        Leaf *a=&w->leaf[j];
        double inertia=2*w->fs*a->mass;
        double k=w->blades*w->stiffness*a->area/w->gap*tension;
        tension_work+=.5*(k-a->k)*sq(a->displacement);
        a->k=k;
        if (w->outward)
            a->h=a->mass*w->decay*sqrt(tension)*(w->columns==5?lower(.2,u[4]):1.);
        double m=inertia+a->h+.5*dt*k;
        a->a=(inertia*a->velocity-k*a->displacement+lip)/m;
        a->b=a->area/m;
        x0+=a->displacement;
        av+=a->area*a->a;
        bv+=a->area*a->b;
    }
    double gap=lower(0.,relaxed+sign*x0),dp=0,jet=0;
    double pressure=u[0]-w->feedback*back;
    double Zfeedback=w->feedback*Z;
    /* In the second pass use an iterated midpoint aperture. The
     * quasi-static diffuser term is evaluated at the effective section. */
    for (int iteration=0;iteration<3;iteration++) {
        double area=w->width*gap;
        double C=1-w->recovery*sq(upper(1.,area/w->throat));
        double G=area*sqrt(2/(w->rho*C));
        dp=difference(1+Zfeedback*bv,Zfeedback*G,pressure-Zfeedback*av);
        jet=G*copysign(sqrt(fabs(dp)),dp);
        double dx=0;
        for (int j=0;j<w->blades;j++) dx+=w->leaf[j].a+w->leaf[j].b*dp;
        gap=lower(0.,relaxed+sign*(x0+.5*dt*dx));
    }
    double dx=0;
    for (int j=0;j<w->blades;j++) dx+=w->leaf[j].a+w->leaf[j].b*dp;
    double dist=relaxed+sign*x0;
    int stop=dist+sign*dt*dx<0;
    /* Unilateral contact between the two blades or the reed and lay.
     * Preserve relative motion in the plane of contact for two leaves. */
    double speed=0,work=0,heat=0;
    if (stop) {
        double required=-sign*dist/dt;
        double target=.5*lower(0.,dist);
        double area=w->width*target;
        double gain=area*sqrt(2/(w->rho*(1-w->recovery*sq(upper(1.,area/w->throat)))));
        dp=difference(1,Zfeedback*gain,pressure-Zfeedback*required*w->leaf[0].area);
        jet=gain*copysign(sqrt(fabs(dp)),dp);
        dx=0;
        for (int j=0;j<w->blades;j++) dx+=w->leaf[j].a+w->leaf[j].b*dp;
        for (int j=0;j<w->blades;j++)
            w->leaf[j].a+=(required-dx)*w->leaf[j].area*w->leaf[j].b/bv;
    }
    double gap_now=relaxed, closing_velocity=0;
    for (int j=0;j<w->blades;j++) {
        Leaf *a=&w->leaf[j];
        double v=a->a+a->b*dp;
        a->displacement+=dt*v;
        a->velocity=2*v-a->velocity;
        speed+=v;
        gap_now+=sign*a->displacement;
        closing_velocity+=a->velocity;
        work+=dt*v*(a->area*dp+lip);
        heat+=dt*sq(v)*a->h;
    }
    if (stop) {
        double inverse_mass=0;
        for (int j=0;j<w->blades;j++) inverse_mass+=1/w->leaf[j].mass;
        for (int j=0;j<w->blades;j++)
            w->leaf[j].velocity-=closing_velocity/(w->leaf[j].mass*inverse_mass);
        w->impact+=work+tension_work-heat-(mech(w)-start);
    }
    w->work+=work+tension_work; w->heat+=heat;
    w->gap_now=lower(0.,gap_now); w->contact+=stop;
    w->flow=jet+w->leaf[0].area*speed;
    w->jet=jet; w->pressure=dp;
    w->inlet=back+Z*w->flow;
    w->cavity_p=w->cavity_g ? 2*w->inlet-w->cavity_p : 0.;
    return w->inlet-incoming_wave;
}

int pipe_run(Instrument *w,int frames,const double *ctrl,double *pcm,double *trace,
             double *opening,double *probe) {
    int stride=(int)(w->fs/2400);
    for (int i=0;i<frames;i++,ctrl+=w->columns,trace+=TRACKS,opening+=(w->holes?w->holes:(w->columns==5?1:3))) {
        double press=0,bore=0,gap=0,flow=0,jet=0,bell=0,velocity=0;
        if (!w->outward && !w->started) {
            for (int j=0;j<w->blades;j++) w->leaf[j].displacement=
                upper(w->gap,ctrl[1]/w->leaf[j].k)/w->blades;
        }
        double before=mech(w);
        w->work=w->heat=w->impact=w->contact=0;
        for (int k=0;k<stride;k++) {
            double t=(k+.5)/stride,u[MAX_CONTROLS];
            for (int j=0;j<w->columns;j++) u[j]=ctrl[j]+t*(ctrl[j+w->columns]-ctrl[j]);
            if (w->outward) {
                if (w->columns==5) {
                    double delta=u[3]-w->valve[0], vmax=4000/w->fs;
                    w->valve[0]+=w->started ? lower(-vmax,upper(vmax,delta)) : delta;
                    opening[0]=w->valve[0];
                } else for (int j=0;j<3;j++) {
                    if (!w->started) w->valve[j]=u[3+j];
                    else {
                        double r=2*PI*88/w->fs;
                        w->travel[j]+=r*(u[3+j]-w->valve[j]-1.85*w->travel[j]);
                        w->valve[j]=unit(w->valve[j]+r*w->travel[j]);
                    }
                    opening[j]=w->valve[j];
                }
            }
            double left,right;
            read_pipe(w,&w->cells[0],&left,&right);
            if (probe) {
                *probe++=2*left+(w->started?0:1/w->cells[0].Y);
                push_right(w,&w->cells[0],left+(w->started?0:1/w->cells[0].Y));
            } else {
                push_right(w,&w->cells[0],drive(w,left,u));
                press+=w->pressure; bore+=w->inlet; gap+=w->gap_now;
                flow+=w->flow; jet+=w->jet;
                for (int j=0;j<w->blades;j++) velocity+=w->leaf[j].velocity;
            }
            int cursor=0;
            for (int j=1;j<w->n-1;j++) {
                Cell *a=&w->cells[j-1],*b=&w->cells[j];
                double next;
                read_pipe(w,b,&left,&next);
                double Y=a->Y+b->Y, Q=2*(right*a->Y+left*b->Y);
                int first=cursor;
                while (cursor<w->holes && w->vent[cursor].plane==j) {
                    Vent *v=&w->vent[cursor];
                    load_vent(w,v,u[2+cursor],u[w->columns-1],probe!=NULL);
                    opening[cursor++]=unit(v->opening);
                    Y+=v->g;
                    Q-=v->b;
                }
                double p=Q/Y;
                for (int h=first;h<cursor;h++) update_vent(w,&w->vent[h],p);
                push_left(w,a,p-right);
                push_right(w,b,p-left);
                right=next;
            }
            Cell *last=&w->cells[w->n-2];
            double q=(2*right+w->bell.Z*w->bell.q)/(1/last->Y+w->bell.Z);
            push_left(w,last,right-q/last->Y);
            emit(w,&w->bell,q,q);
            bell+=q;
            double value=mic(w);
            if ((k+1)%(stride/20)==0) *pcm++=value;
            w->started=1;
        }
        double energy=mech(w);
        if (!isfinite(energy) || energy>.5 || !isfinite(bell)) return i+1;
        trace[0]=press/stride; trace[1]=velocity/stride;
        trace[2]=bore/stride; trace[3]=gap/stride;
        trace[4]=flow/stride; trace[5]=jet/stride;
        trace[6]=w->leaf[0].displacement; trace[7]=w->leaf[1].displacement;
        trace[8]=w->contact/stride; trace[9]=energy;
        trace[10]=w->work; trace[11]=w->heat; trace[12]=w->impact;
        trace[13]=energy-before-w->work+w->heat+w->impact;
        trace[14]=bell/stride;
    }
    return 0;
}
