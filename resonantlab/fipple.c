/* Physical stationary flues. Reuse passive lines, radiation loads, shunt
 * chimneys and the energy ledger of the transverse-flute engine. The jet
 * is formed by a duct and a fixed lip. The windchest supplies a finite
 * volume through a resistive regulator, each key has its own pallet. */
#include "flutes.c"
#define RANK 13
#define DIAG 12
typedef struct {
    Wind w;
    double height, offset, friction, area, wind;
    double aperture, slope, convection;
} Duct;
typedef struct {
    int organ, n, stride;
    double chest, compliance, feed;
    Duct q[RANK];
} Bank;
size_t bank_size(void){return sizeof(Bank);}
int bank_init(Bank *b,int organ,const int *count,const double *profile,const double *settings){
    memset(b,0,sizeof *b);
    b->organ=organ;b->n=organ?RANK:1;b->stride=(int)(settings[0]/2400.);
    b->feed=settings[10];b->compliance=settings[11];
    if(b->stride!=40&&b->stride!=80)return 1;
    for(int i=0;i<b->n;i++,settings+=17,profile+=PLANES*9){
        Duct *q=b->q+i;
        int rc=wind_init(&q->w,count[i],organ?1:8,profile,settings);
        if(rc)return rc;
        q->convection=settings[16];
        q->height=settings[12];q->offset=settings[13];
        q->friction=settings[14];q->area=settings[15];
        /* Pipe positions relative to a point 1 m directly in front. */
        if(organ){
            double r=hypot(1.,(i-6)*.086);
            double d=r*q->w.fs/q->w.c;
            Junction *m=q->w.node+1;
            m->spread=q->w.rho/(4*PI*r);
            m->delay=(int)d;m->fraction=d-m->delay;
        }
    }
    return 0;
}
/* Bernoulli and linear laminar slot pressure losses in series.
 * Air resistance through the valve and the fixed slot scales as v^2. */
static inline double discharge(const Duct *q,double p,double open){
    if(p<=0.||open<=0.)return 0.;
    double ratio=q->area/(open*1.5e-4);
    double k=.5*q->w.rho*(1+ratio*ratio);
    return 2*p/(q->friction+sqrt(sq(q->friction)+4*k*p));
}
static inline double fixed_jet(Duct *q,double offset){
    Wind *w=&q->w;
    double u=q->wind,h=q->height;
    /* In mouth() .4*speed is the convective velocity. */
    w->speed=u*q->convection/.4;
    double tau=min2(TRAVEL-2,2.+w->fs*w->width/max2(.01,w->speed));
    int m=(int)tau;
    double f=tau-m;
    int a=(w->write-m)&(TRAVEL-1);
    double v=(1-f)*w->transit[a]+f*w->transit[(a-1)&(TRAVEL-1)];
    const double b=.4*h;
    double grow=exp(min2(4.9,.3*w->width/h));
    double eta=w->feedback*h*grow*v/max2(u,1.);
    double separation=4/PI*sqrt(2*h*w->width);
    double drive=w->rho*separation*u*b/w->width*tanh((eta-offset)/b);
    double jump=w->fs*(drive-w->source);
    w->source=drive;
    return jump;
}
/* Solve for reservoir pressure with all valves drawing simultaneously.
 * Each branch receives one pressure. The monotone scalar equation can
 * be solved analytically when valve loss dominates, or by Newton here. */
static inline void chest(Bank *b,const double *ctrl,double t,int width,double *sum){
    double pin=interpolate(ctrl,0,width,t),dt=1./b->q[0].w.fs;
    double rate=2*PI*65*dt;
    double G=b->feed*interpolate(ctrl,14,width,t);
    for(int i=0;i<RANK;i++){
        Duct *q=b->q+i;
        double command=interpolate(ctrl,i+1,width,t)/.009;
        q->slope+=rate*(command-q->aperture-2*q->slope);
        q->aperture+=rate*q->slope;
        if(command==0.&&q->aperture<1e-11)q->slope=q->aperture=0.;
    }
    double k=b->compliance/dt+G;
    double rhs=b->chest*b->compliance/dt+G*pin;
    double p=rhs/k;
    for(int step=0;step<8&&p>0;step++){
        double a=k*p-rhs,dp=k;
        for(int i=0;i<RANK;i++){
            Duct *q=b->q+i;
            if(q->aperture<=0.)continue;
            double u=discharge(q,p,q->aperture);
            a+=u*q->area;
            dp+=q->area*u/(2*p-q->friction*u);
        }
        if(fabs(a)<1e-15)break;
        p=max2(.01*p,p-a/dp);
    }
    b->chest=p;
    *sum=0.;
    for(int i=0;i<RANK;i++){
        Duct *q=b->q+i;
        q->wind=discharge(q,p,q->aperture);
        *sum+=q->area*q->wind;
    }
}
static inline double step(Duct *q,int closed,double source,const double *ctrl,int width,
                          double t,double leak,int probe,double *pressure){
    Wind *w=&q->w;
    double a=arrive(w,w->seg,&w->seg[0].right);
    double b=arrive(w,w->seg,&w->seg[0].left);
    w->seg[0].right.q[w->seg[0].cursor]=b;
    for(int i=1;i<w->n;i++){
        Segment *l=w->seg+i-1,*r=w->seg+i;
        Junction *v=w->node+i;
        double p,next=0;
        if(i==w->n-1){
            if(closed)p=2*a;
            else{
                double out=(2*a+v->rad.z*v->rad.qr)/(1/l->Y+v->rad.z);
                p=2*a-out/l->Y;
                radiate(w,v,out);
                emit(w,v,out);
            }
        }else{
            next=arrive(w,r,&r->right);b=arrive(w,r,&r->left);
            double Y=l->Y+r->Y,B=2*(a*l->Y+b*r->Y);
            if(i==1){
                p=mouth(w,v,source,Y,B,probe);
                *pressure=p;
            }else if(v->port>0){
                double u=interpolate(ctrl,v->port,width,t),m=min2(1.,leak/v->S);
                p=hole(w,v,Y,B,u+(1.-u)*m,0.);
            }else p=B/Y;
            r->right.q[r->cursor]=p-b;
        }
        l->left.q[l->cursor]=p-a;
        a=next;
        if(++l->cursor==l->length)l->cursor=0;
    }
    w->started=1;
    return microphone(w);
}
/* [frame][pipe][diagnostic], SI. Only explicitly requested probes replace
 * the jet, with a single unit pressure pulse, never in an audio example. */
int bank_run(Bank *b,int n,const double *u,double *out,double *d,double *supply,
             int probe,double *obs){
    int width=b->organ?15:11;
    for(int j=0;j<n;j++,u+=width,d+=b->n*DIAG,supply+=2){
        for(int i=0;i<b->n;i++){
            Wind *w=&b->q[i].w;
            w->work=w->loss=w->vortex=0.;
        }
        for(int k=0;k<b->stride;k++){
            double t=(k+.5)/b->stride,r=0.,flow=0.;
            if(b->organ)chest(b,u,t,width,&flow);
            else{
                b->chest=interpolate(u,0,width,t);
                Duct *q=b->q;
                q->wind=2*b->chest/(q->friction+sqrt(sq(q->friction)+2*q->w.rho*b->chest));
                flow=q->wind*q->area;
            }
            supply[0]+=b->chest/b->stride;supply[1]+=flow/b->stride;
            for(int i=0;i<b->n;i++){
                Duct *q=b->q+i;
                Wind *w=&q->w;
                if(probe>=0&&probe!=i)continue;
                if(probe<0&&b->organ&&!w->started&&q->wind==0.)continue;
                double offset=q->offset+(b->organ?0.:interpolate(u,9,width,t));
                double v=probe>=0 ? !w->started:fixed_jet(q,offset);
                double p;
                double s=step(q,b->organ,v,u,width,t,b->organ?0.:interpolate(u,10,width,t),probe>=0,&p);
                if(obs)*obs++=w->amplitude;
                double *z=d+i*DIAG;
                z[0]+=p/b->stride;z[1]+=w->amplitude/b->stride;
                z[2]+=q->wind/b->stride;z[3]+=s*s/b->stride;
                z[4]+=q->wind*q->area/b->stride;
                z[5]=q->aperture;
                r+=s;
            }
            if((k+1)%(b->stride/20)==0)*out++=r;
        }
        for(int i=0;i<b->n;i++){
            Wind *w=&b->q[i].w;
            if(!w->started)continue;
            double *z=d+i*DIAG;
            z[6]=stored(w);z[7]=w->work/w->fs;
            z[8]=w->vortex/w->fs;z[9]=w->loss/w->fs;
            z[10]=z[6]-w->energy-z[7]+z[8]+z[9];
            z[11]=w->source;
            w->energy=z[6];
            if(!isfinite(w->energy)||w->energy>2.)return j+1;
        }
    }
    return 0;
}
