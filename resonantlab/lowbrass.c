/* Reuse the lip solver, outgoing waves, delay lines and microphone.
 * Brass valves are normalized by their physical travel before C entry.
 * Each long bypass carries five serial passive thermal-viscous sections. */
#define pipe_size short_size
#define pipe_run short_run
#define pipe_init short_init
#include "reeds.c"
#undef pipe_run
#undef pipe_init
#undef pipe_size

typedef struct { Instrument air; int rotor; } LowInstrument;
size_t pipe_size(void) { return sizeof(LowInstrument); }

int pipe_init(LowInstrument *z,const double *cfg,int n,const double *tube,
              int holes,const double *ports) {
    Instrument *w=&z->air;
    double c[17];
    memcpy(c,cfg,sizeof(c));
    c[15]*=.2;
    int code=short_init(w,c,n,tube,holes,ports);
    if(code || holes || !w->outward) return code?code:1;
    w->loss_scale=cfg[15];z->rotor=(int)cfg[17];
    for(int j=0;j<n-1;j++) {
        Line *L=&w->cells[j].straight;
        double a=0;
        for(int k=0;k<5;k++) a+=(L->gain[k]*=5.);
        if(a>.98) return 6;
    }
    return 0;
}

static double branch(const Instrument *w,const Line *l,Wave *r) {
    double u=incoming(w,l,r,0.);
    for(int i=0;i<4;i++) u=absorption(w,l,u,r->extension[i],1.);
    return u;
}
static double port_area(double fraction,int rotor) {
    /* Overlap of circular ports (chord or rectilinear travel). */
    if (fraction<=0.) return 1.;
    if (fraction>=1.) return 0.;
    double d=rotor?sqrt(2.)*sin(.25*PI*fraction):fraction;
    d=unit(d);
    return 2./PI*(acos(d)-d*sqrt(1.-d*d));
}
static void low_read(Instrument *w,Cell *s,int rotor,double *a,double *b) {
    double left=incoming(w,&s->straight,&s->straight.left,0.);
    double right=incoming(w,&s->straight,&s->straight.right,0.);
    if(s->path>0) {
        double v=w->valve[s->path-1];
        double direct=port_area(v,rotor), side=port_area(1-v,rotor);
        /* The area ratio controls wave power. An orthogonal rotation
         * preserves stored waves in the inactive part of the switch. */
        double co=sqrt(direct/(direct+side)),si=sqrt(side/(direct+side));
        s->short_mix=co;s->long_mix=si;
        double l=branch(w,&s->loop,&s->loop.left);
        double r=branch(w,&s->loop,&s->loop.right);
        s->return_left=co*l-si*left;s->return_right=co*r-si*right;
        left=co*left+si*l;right=co*right+si*r;
    }
    *a=left;*b=right;
}
int pipe_run(LowInstrument *z,int frames,const double *ctrl,double *pcm,
             double *trace,double *opening,double *probe) {
    Instrument *w=&z->air;
    int stride=(int)(w->fs/2400),rotor=z->rotor;
    double omega=2*PI*(rotor?72.:51.)/w->fs;
    for(int i=0;i<frames;i++,ctrl+=6,trace+=TRACKS,opening+=3) {
        double before=mech(w);
        w->work=w->heat=w->impact=w->contact=0.;
        memset(trace,0,TRACKS*sizeof(double));
        for(int k=0;k<stride;k++) {
            double u[6],t=(k+.5)/stride;
            for(int j=0;j<6;j++) u[j]=ctrl[j]+t*(ctrl[j+6]-ctrl[j]);
            for(int j=0;j<3;j++) {
                if(!w->started) w->valve[j]=u[3+j];
                else {
                    w->travel[j]+=omega*(u[3+j]-w->valve[j]-1.85*w->travel[j]);
                    w->valve[j]=unit(w->valve[j]+omega*w->travel[j]);
                }
                opening[j]=w->valve[j];
            }
            double left,right;
            low_read(w,w->cells,rotor,&left,&right);
            if(probe) {
                double a=w->started?0:1./w->cells[0].Y;
                *probe++=2*left+a;push_right(w,w->cells,left+a);
            } else {
                push_right(w,w->cells,drive(w,left,u));
                trace[0]+=w->pressure;trace[1]+=w->leaf[0].velocity+w->leaf[1].velocity;
                trace[2]+=w->inlet;trace[3]+=w->gap_now;trace[4]+=w->flow;trace[5]+=w->jet;
            }
            for(int j=1;j<w->n-1;j++) {
                Cell *a=&w->cells[j-1],*b=&w->cells[j];double next;
                low_read(w,b,rotor,&left,&next);
                double p=2*(right*a->Y+left*b->Y)/(a->Y+b->Y);
                push_left(w,a,p-right);push_right(w,b,p-left);
                right=next;
            }
            Cell *last=&w->cells[w->n-2];
            double q=(2*right+w->bell.Z*w->bell.q)/(1/last->Y+w->bell.Z);
            push_left(w,last,right-q/last->Y);
            emit(w,&w->bell,q,q);
            trace[14]+=q;
            double value=mic(w);
            if((k+1)%(stride/20)==0) *pcm++=value;
            w->started=1;
        }
        double e=mech(w);
        if(!isfinite(e)||e>.5||!isfinite(trace[14])) return i+1;
        for(int j=0;j<6;j++) trace[j]/=stride;
        trace[6]=w->leaf[0].displacement;trace[7]=w->leaf[1].displacement;
        trace[8]=w->contact/stride;trace[9]=e;trace[10]=w->work;trace[11]=w->heat;
        trace[12]=w->impact;trace[13]=e-before-w->work+w->heat+w->impact;
        trace[14]/=stride;
    }
    return 0;
}
