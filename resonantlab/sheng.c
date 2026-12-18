/* Sheng. Every tongue is a reciprocal pressure/volume transducer. The
 * chamber supplies all pipes including uncovered (detuned) pipes.
 * Share passive propagation, vent loads and radiation with reeds.c. */
#include "reeds.c"

#define PIPES 17
#define COLUMNS (PIPES+2)
#define TRACK 8
#define OBS 6
typedef struct {
    Line tube[2];
    Vent finger;
    Outlet end;
    double area,perimeter,Z,Y,k,m,h;
    double x,v,a,b,g,back,dp,q;
} Pipe;
typedef struct {
    Instrument air;
    Pipe pipes[PIPES];
    double chamber,breath,C,L,R,coupling;
} Sheng;

size_t sheng_size(void) { return sizeof(Sheng); }

int sheng_init(Sheng *s,const double *c,const double *data) {
    memset(s,0,sizeof *s);
    Instrument *w=&s->air;
    w->fs=c[0]; w->rho=c[1]; w->c=c[2]; w->loss_scale=1.;
    s->C=2*w->fs*c[3]/(w->rho*sq(w->c));
    s->R=c[4]; s->L=2*w->fs*c[5]; s->coupling=c[6];
    const double pole[4]={120,700,3200,30000};
    for (int i=0;i<4;i++) w->lp[i]=PI*pole[i]/(w->fs+PI*pole[i]);
    for (int i=0;i<PIPES;i++,data+=11) {
        Pipe *p=&s->pipes[i];
        double length=data[0],r=data[1],x=data[2],a=data[3],h=data[4];
        if (init_line(w,&p->tube[0],x,r)||init_line(w,&p->tube[1],length-x,r)) return 1;
        p->Z=w->rho*w->c/(PI*r*r); p->Y=1/p->Z;
        p->m=data[5]; p->k=data[6]; p->h=data[7];
        p->area=data[8]; p->perimeter=data[9];
        Vent *v=&p->finger;
        v->area=PI*a*a;
        v->Z0=2*w->fs*w->rho*(.5*h+.48*a)/v->area;
        v->Z1=w->fs*w->rho*h/v->area;
        v->Zc=.5*w->rho*sq(w->c)/(w->fs*v->area*h);
        v->R=.002*w->rho*w->c/v->area;
        outlet(w,&v->radiation,a,.68,hypot(1.,length-x));
        outlet(w,&p->end,r,.6133,data[10]);
        if (v->radiation.delay>=RING-1 || p->end.delay>=RING-1) return 2;
    }
    return 0;
}

/* Take one propagation step up to the two sides of the tongue. */
static void tube(Instrument *w,Pipe *p,double coverage,int probe) {
    Line *a=&p->tube[0],*b=&p->tube[1];
    double back=incoming(w,a,&a->left,0.);
    double f=incoming(w,a,&a->right,0.);
    double g=incoming(w,b,&b->left,0.);
    double h=incoming(w,b,&b->right,0.);
    p->back=2*back;
    Vent *v=&p->finger;
    load_vent(w,v,1-coverage,0,probe);
    double press=(2*(f+g)*p->Y-v->b)/(2*p->Y+v->g);
    update_vent(w,v,press);
    a->left.history[w->head]=press-f;
    b->right.history[w->head]=press-g;
    double q=(2*h+p->end.Z*p->end.q)/(p->Z+p->end.Z);
    b->left.history[w->head]=h-p->Z*q;
    emit(w,&p->end,q,q);
}

/* The symmetric tongue passes through its frame. Its discharge area depends
 * on absolute deflection and is rounded over the edge of the reed slot. */
static void prepare(Pipe *p,double fs,double leak) {
    double m=2*fs*p->m;
    double z=m+p->h+.5*p->k/fs;
    p->a=(m*p->v-p->k*p->x)/z;
    p->b=p->area/z;
    double mid=p->x+.5*(p->a+p->b*p->dp)/fs;
    double open=p->perimeter*(sqrt(sq(mid)+sq(.000045))-.000045);
    p->g=(leak*1.e-6+open)*sqrt(2./1.204);
}

static double flow(Pipe *p,double chamber,double coupling) {
    double z=coupling*p->Z;
    double b=chamber-coupling*p->back-z*p->area*p->a;
    p->dp=difference(1+z*p->area*p->b,z*p->g,b);
    double jet=p->g*copysign(sqrt(fabs(p->dp)),p->dp);
    p->q=jet+p->area*(p->a+p->b*p->dp);
    return p->q;
}

int sheng_run(Sheng *s,int frames,const double *knots,double *audio,
              double *summary,double *voices,int probe,double *response,int monitor,double *diag) {
    Instrument *w=&s->air;
    int count=(int)(w->fs/2400);
    if (probe>PIPES || monitor>PIPES) return -1;
    for (int i=0;i<frames;i++,knots+=COLUMNS,summary+=TRACK,voices+=OBS*PIPES) {
        double residual=0,energy=0;
        memset(summary,0,sizeof(double)*TRACK);
        memset(voices,0,sizeof(double)*OBS*PIPES);
        for (int j=0;j<count;j++) {
            double t=(j+.5)/count;
            double u[COLUMNS];
            for (int a=0;a<COLUMNS;a++) u[a]=knots[a]+t*(knots[COLUMNS+a]-knots[a]);
            for (int a=0;a<PIPES;a++) {
                if (probe && a+1!=probe) continue;
                Pipe *p=&s->pipes[a];
                tube(w,p,u[a+1],probe);
                if (probe) {
                    double inc=w->started?0:p->Z;
                    *response++=p->back+inc;
                    p->tube[0].right.history[w->head]=.5*p->back+inc;
                } else prepare(p,w->fs,u[COLUMNS-1]);
            }
            if (!probe) {
                /* Finite reservoir and inlet inertance. Fixed-point correction
                 * for the common pressure uses all 17 nonlinear admittances. */
                double Y=1./(s->L+s->R);
                double base=(u[0]+s->L*s->breath)*Y;
                double press=s->chamber,total=0;
                for (int pass=0;pass<3;pass++) {
                    total=0;
                    for (int a=0;a<PIPES;a++) total+=flow(&s->pipes[a],press,s->coupling);
                    if (pass<2) press=(base+s->C*s->chamber-total)/(s->C+Y);
                }
                double q=base-Y*press;
                double drift=s->C*(press-s->chamber)+total-q;
                s->breath=2*q-s->breath;
                s->chamber=2*press-s->chamber;
                double speed=0;
                energy=0;
                for (int a=0;a<PIPES;a++) {
                    Pipe *p=&s->pipes[a];
                    p->tube[0].right.history[w->head]=.5*p->back+p->Z*p->q;
                    double mid=p->a+p->b*p->dp;
                    double initial=.5*(p->m*sq(p->v)+p->k*sq(p->x));
                    p->x+=mid/w->fs;
                    p->v=2*mid-p->v;
                    double final=.5*(p->m*sq(p->v)+p->k*sq(p->x));
                    residual+=final-initial-(p->area*p->dp*mid-p->h*mid*mid)/w->fs;
                    energy+=final;
                    speed+=sq(mid);
                    double *v=voices+a*OBS;
                    v[0]=p->x;
                    v[1]+=mid/count;
                    v[2]+=(p->back+p->Z*p->q)/count;
                    v[3]+=p->q/count;
                    v[4]+=p->end.last_flow/count;
                    v[5]=1-unit(p->finger.opening);
                }
                if (monitor) {
                    Pipe *p=&s->pipes[monitor-1];
                    *diag++=p->x;
                    *diag++=p->back+p->Z*p->q;
                }
                summary[0]+=(u[0]-press)/count;
                summary[1]+=sqrt(speed/PIPES)/count;
                summary[2]+=press/count;
                summary[3]+=q/count;
                summary[4]+=total/count;
                summary[5]=lower(summary[5],fabs(drift));
            }
            double value=mic(w);
            if ((j+1)%(count/20)==0) *audio++=value;
            w->started=1;
        }
        if (!isfinite(energy)||energy>.1||fabs(s->chamber)>1.e6) return i+1;
        summary[6]=energy;
        summary[7]=residual;
    }
    return 0;
}
