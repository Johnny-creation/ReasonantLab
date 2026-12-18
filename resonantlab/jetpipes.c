/* Reuse the passive waveguide elements, exposed end loads, energy bookkeeping
 * and delayed jet of the transverse-flute kernel. No nominal pitches. */
#include "flutes.c"
#define BANK_N 16
#define NVAR 9
typedef struct {
    int number, mode, stride;
    double center[BANK_N], radius[BANK_N];
    Wind pipes[BANK_N];
} Rank;
size_t jet_size(void){return sizeof(Rank);}

int jet_init(Rank *g,int count,int mode,const int* rows,const double* profile,const double* cfg){
    memset(g,0,sizeof *g);
    if(count<1 || count>BANK_N || mode<0 || mode>2)return 1;
    g->number=count;g->mode=mode;g->stride=(int)(cfg[0]/2400.);
    for(int i=0;i<count;i++,profile+=9*PLANES,cfg+=13){
        Wind *w=g->pipes+i;
        if(wind_init(w,rows[i],(int)cfg[10],profile,cfg))return 1;
        g->center[i]=cfg[11];g->radius[i]=cfg[12];
        if(mode==2){
            double d=hypot(1.,g->center[i]),t=d*w->fs/w->c;
            Junction *mouth=w->node;
            mouth->spread=w->rho/(4.*PI*d);
            mouth->delay=(int)t;mouth->fraction=t-mouth->delay;
        }
    }
    return 0;
}

/* Project the air ribbon onto pipe entrances. Gaussian transverse kinetic
 * energy density, integrated over the opening. Energy outside escapes. */
static inline double coverage(double d,double r,double sigma){
    double k=.7071067811865475/sigma;
    return max2(0.,.5*(erf((d+r)*k)-erf((d-r)*k)));
}

/* The notch and the panpipes have no cork-to-window upstream stub. The
 * mouth looks into a single downstream characteristic admittance there. */
static inline double tick(Wind *w,int mode,double jump,const double *u,int width,
                          double t,double leak,int probe,double *mouth_p){
    Segment *first=w->seg;
    double a=arrive(w,first,&first->right),b=arrive(w,first,&first->left);
    if(mode){
        *mouth_p=mouth(w,w->node,jump,first->Y,2*b*first->Y,probe);
        first->right.q[first->cursor]=*mouth_p-b;
    }else first->right.q[first->cursor]=b;
    for(int i=1;i<w->n;i++){
        Segment *l=w->seg+i-1,*r=w->seg+i;
        Junction *v=w->node+i;
        double p,next=0.;
        if(i==w->n-1){
            if(mode==2)p=2*a; /* solid wax closure */
            else{
                double q=(2*a+v->rad.z*v->rad.qr)/(1/l->Y+v->rad.z);
                p=2*a-q/l->Y;
                radiate(w,v,q);emit(w,v,q);
            }
        }else{
            next=arrive(w,r,&r->right);b=arrive(w,r,&r->left);
            double Y=l->Y+r->Y,B=2*(a*l->Y+b*r->Y);
            if(mode==0&&i==1){
                p=mouth(w,v,jump,Y,B,probe);
                *mouth_p=p;
            }else if(v->copies){
                double q=v->port?interpolate(u,v->port+2,width,t):1.;
                double exposed=min2(1.,leak*1e-6/v->S);
                p=hole(w,v,Y,B,w->ports==16?q:q+(1-q)*exposed,leak);
            }else p=B/Y;
            r->right.q[r->cursor]=p-b;
        }
        l->left.q[l->cursor]=p-a;a=next;
        if(++l->cursor==l->length)l->cursor=0;
    }
    w->started=1;
    return microphone(w);
}

int jet_run(Rank *g,int frames,const double *u,double *out,double *data,double *keys,
            int probe,double *response){
    int width=g->mode==2?5:g->pipes[0].ports+4;
    int stride=g->stride;
    for(int f=0;f<frames;f++,u+=width,data+=g->number*NVAR){
        for(int i=0;i<g->number;i++){
            Wind *w=g->pipes+i;
            w->work=w->vortex=w->loss=0;
        }
        for(int k=0;k<stride;k++){
            double t=(k+.5)/stride,s=0.;
            double pressure=interpolate(u,0,width,t);
            double angle=interpolate(u,1,width,t);
            double h=.001*interpolate(u,2,width,t);
            double x=.001*interpolate(u,3,width,t);
            double extra=interpolate(u,width-1,width,t);
            for(int i=0;i<g->number;i++){
                Wind *w=g->pipes+i;
                if(probe>=0&&i!=probe)continue;
                double fraction=g->mode==2?coverage(x-g->center[i],g->radius[i],max2(.0001,.001*extra)):1.;
                double p=0.,input=pressure*fraction;
                double *d=data+i*NVAR;
                d[8]+=fraction/stride;
                if(g->mode==2&&input==0.&&!w->started&&probe<0)continue;
                double jump=probe>=0?!w->started:jet(w,input,angle,h);
                double a=tick(w,g->mode,jump,u,width,t,extra,probe>=0,&p);
                d[0]+=p/stride;d[1]+=w->amplitude/stride;d[2]+=w->speed/stride;
                d[7]+=a*a/stride;
                if(response)*response++=w->amplitude;
                s+=a;
            }
            if((k+1)%(stride/20)==0)*out++=s;
        }
        for(int i=0;i<g->number;i++){
            Wind *w=g->pipes+i;
            if(!w->started)continue;
            double *d=data+i*NVAR;
            d[3]=w->work/w->fs;d[4]=w->vortex/w->fs;d[5]=stored(w);
            d[6]=d[5]-w->energy-d[3]+d[4]+w->loss/w->fs;
            w->energy=d[5];
            if(!isfinite(d[5])||d[5]>5.)return f+1;
            if(g->mode!=2){
                for(int j=1;j<w->n-1;j++){
                    Junction *v=w->node+j;
                    if(v->port>0)keys[f*w->ports+v->port-1]=max2(0.,min2(1.,v->aperture));
                }
            }
        }
    }
    return 0;
}
