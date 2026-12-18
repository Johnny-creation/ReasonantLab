/* Suspended bar, persistent tip and modal state. SI, no note or sample inputs. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>
#define MODES 128
#define NCTRL 6
#define MAX_DELAY 1024
typedef struct {
    double q[MODES],v[MODES],x,u,acc[MODES];
    double history[MAX_DELAY][MODES];
    double prev;
    int pos;
#ifdef RL_CAPTURE
    float *probe;
#endif
} Triangle;
#ifdef RL_CAPTURE
void bar_probe(Triangle*s,float*data){s->probe=data;}
#endif
size_t ring_bytes(void) {return sizeof(Triangle);}

int ring_block(Triangle *s, int n,int width,int sub,int lo,int hi,const double *coef,
 const double *contact,const double *brake,const double *drive,const double *mic,
 const double *params,double *samples,double *obs,double *vibration){
#ifdef RL_CAPTURE
    float *trace=s->probe;s->probe=NULL;
#endif
    if(width<1 || width>MODES || lo<0 || hi>=MAX_DELAY || sub<2)return 1;
    const double dt=1./(48000.*sub), stiff=params[0],mass=params[1];
    const double *co=coef,*sv=coef+width,*sq=coef+2*width,*dec=coef+3*width;
    for(int i=0;i<n;i++){
        const double *c=drive+i*NCTRL,*p=contact+i*width,*b=brake+i*3*width;
        double *r=obs+i*10;
        double vdrive=2400.*(c[NCTRL]-c[0]);
        for(int a=0;a<20;a++){
            for(int j=0;j<width;j++)s->acc[j]=s->v[j];
            for(int k=0;k<sub;k++){
                double u=(a*sub+k)/(20.*sub),q=0.,v[3]={0.};
                double hand=c[0]+u*(c[NCTRL]-c[0]);
                double squeeze=c[3]+u*(c[NCTRL+3]-c[3]);
                for(int j=0;j<width;j++){
                    q+=p[j]*s->q[j];
                    if(squeeze>0.)for(int z=0;z<3;z++)v[z]+=s->v[j]*b[z*width+j];
                }
                /* Suspension enters the eigensystem. Finger pads absorb
                   energy through the three local components of velocity. */
                double d=fmax(0.,s->x-params[4]-q);
                double f=stiff*d*sqrt(d);
                double Z=c[5]*(1.-exp(-squeeze/1.8));
                double reaction=params[2]*(hand-s->x)+params[3]*(vdrive-s->u);
#ifdef RL_CAPTURE
                if(trace){
                    *trace++=f;*trace++=reaction;*trace++=s->x;*trace++=s->u;*trace++=q;
                }
#endif
                double dv=dt*(reaction-f)/mass;
                s->u+=dv;s->x+=dt*s->u;
                for(int j=0;j<width;j++){
                    double u0=s->v[j]+dt*(p[j]*f-Z*(v[0]*b[j]+v[1]*b[width+j]+v[2]*b[2*width+j]));
                    double q0=s->q[j];
                    s->q[j]=co[j]*q0+sv[j]*u0;
                    s->v[j]=(co[j]*u0-sq[j]*q0)*dec[j];
                }
                r[0]+=f*dt*2400.;r[1]+=reaction*dt*2400.;
                r[2]=fmax(f,r[2]);r[3]=fmax(d,r[3]);
                if(s->prev>0. && f==0.)r[4]=fmin(r[4],s->u);
                s->prev=f;
                r[5]+=dt*Z*(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);
            }
            double *now=s->history[s->pos];
            for(int j=0;j<width;j++)now[j]=48000.*(s->v[j]-s->acc[j]);
            double pressure=0.;
            for(int lag=lo;lag<=hi;lag++){
                const double *past=s->history[(s->pos-lag+MAX_DELAY)%MAX_DELAY];
                const double *h=mic+(lag-lo)*width;
                for(int j=0;j<width;j++)pressure+=past[j]*h[j];
            }
            samples[20*i+a]=pressure;
            s->pos=(s->pos+1)%MAX_DELAY;
        }
        r[6]=s->x;r[7]=s->u;
        for(int j=0;j<width;j++){
            double q=s->q[j],v=s->v[j];
            vibration[i*width+j]=q;
            r[8]+=.5*(v*v+coef[4*width+j]*q*q);
            r[9]+=p[j]*v;
        }
        if(!isfinite(r[8]) || r[8]>5.)return 2;
    }
    return 0;
}

