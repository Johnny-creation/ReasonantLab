/* Driven free reeds, SI. Each reed is a damped clamped-free strip.
   Conserved flow at the reservoir, semi-implicit orifice + inertance at
   each port. No waveform, oscillation source or input pitch. */
#include <math.h>
#include <string.h>
#include <stddef.h>
#define PORTS 32
#define MAXR (2*PORTS)
enum {OBS=11,STATS=6};
typedef struct{
    double m,k,r,area,gap,edge,orient,clear,tip;
    double x,v,bias,flap,a,b,g;
} Tongue;
typedef struct{
    double q,p,opening,m,R,sumA,sumB,jet,dp,next,dq;
} Duct;
typedef struct{
    int n,nr,typ,sub;
    double h,V,face,driveR,driveL,leak,plenum,feed,pos,oldq,lp,lp2,ambient;
    Duct duct[PORTS];
    Tongue foil[MAXR];
} Wind;
size_t wind_size(void){return sizeof(Wind);}
void wind_init(Wind *w,int typ,int n,int voices,int sub,const double *phys,const double *param){
    memset(w,0,sizeof(*w));
    w->typ=typ;w->n=n;w->nr=voices;w->sub=sub;w->h=1./(48000*sub);
    w->V=param[0];w->face=param[1];w->driveR=param[2];w->driveL=param[3];
    w->leak=param[4];
    for(int i=0;i<n;i++){
        w->duct[i].m=param[5]/w->h;
        w->duct[i].R=param[6];
        for(int j=0;j<voices;j++,phys+=9){
            Tongue *s=w->foil+voices*i+j;
            s->m=phys[0];s->k=phys[1];s->r=phys[2];s->area=phys[3];
            s->gap=phys[4];s->edge=phys[5];s->orient=phys[6];s->clear=phys[7];
            s->tip=phys[8];
        }
    }
}
static inline double flow(Duct *d,double chamber){
    if(d->opening<1.e-8){d->next=0;d->dp=0;d->dq=0;return 0;}
    const double Z=d->R+d->m+1.1e6*(1./(d->opening*d->opening)-1.);
    double rhs=chamber+d->m*d->q-Z*d->sumA;
    double b=Z*d->jet;
    double c=1.+Z*d->sumB;
    /* Solve (1+Z*B)dp+Z*G sign(dp)sqrt(|dp|)=rhs exactly. */
    double mag=2.*fabs(rhs)/(sqrt(b*b+4*c*fabs(rhs))+b+1.e-40);
    d->dp=copysign(mag*mag,rhs);
    d->next=d->sumA+d->sumB*d->dp+d->jet*copysign(mag,rhs);
    double deriv=d->sumB+.5*d->jet/(mag+1.e-24);
    d->dq=deriv/(1.+Z*deriv);
    return d->next;
}
int wind_run(Wind *w,int n,const double *u,double *pcm,double *out,double *reed,double *ports){
    double h=w->h;
    int ns=20*w->sub,nc=w->n+2;
    for(int t=0;t<n;t++,u+=nc,out+=OBS,reed+=STATS*w->n*w->nr,ports+=4*w->n){
        double peak=0,err=0;
        for(int step=1;step<=ns;step++){
            double power=(double)step/ns;
            double cmd=u[0]+power*(u[nc]-u[0]);
            double leak=w->leak+1.e-6*(u[nc-1]+power*(u[2*nc-1]-u[nc-1]));
            double Y,source;
            if(w->typ==1){
                double next=fmax(-.074,fmin(.064,w->pos+h*.001*cmd));
                source=(next-w->pos)/h*w->face;
                w->pos=next;Y=0.;
            }else{
                double resistance=w->driveR+w->driveL/h;
                Y=1./resistance;
                source=Y*(cmd+w->driveL/h*w->feed);
            }
            double C=(w->V-w->face*w->pos)/(1.204*343.*343.*h);
            for(int i=0;i<w->n;i++){
                Duct *d=w->duct+i;
                const double target=u[i+1]+power*(u[nc+i+1]-u[i+1]);
                d->opening+=h/(.0013+h)*(target-d->opening);
                d->sumA=0.;d->sumB=0.;d->jet=0.;
                for(int j=0;j<w->nr;j++){
                    Tongue *s=w->foil+i*w->nr+j;
                    /* Leather nonreturn flaps on accordion; open comb on harp. */
                    double open=w->typ==1?(.5+.5*tanh(s->orient*d->p/32.)):1.;
                    s->flap+=h/(.00041+h)*(open-s->flap);
                    double active=w->typ==1?.002+.998*s->flap:1.;
                    /* Midstep velocity is affine in the instantaneous pressure. */
                    double I=2.*s->m/h;
                    double den=I+s->r+.5*h*s->k;
                    s->a=(I*s->v-s->k*s->x)/den;
                    s->b=s->area*active/den;
                    double distance=s->gap-s->orient*(s->x+.5*h*s->v);
                    s->g=active*s->edge*hypot(distance,s->clear);
                    d->jet+=s->g;
                    d->sumA+=s->area*active*s->a;
                    d->sumB+=s->area*active*s->b;
                }
            }
            double pressure=w->plenum,sum=0,bleed=0,balance=0;
            for(int pass=0;pass<5;pass++){
                double derivative=C+Y;
                sum=0;
                for(int i=0;i<w->n;i++){
                    Duct *d=w->duct+i;
                    sum+=flow(d,pressure);
                    derivative+=d->dq;
                }
                double v=sqrt(fabs(pressure)+1.);
                double g=leak*.65*sqrt(2./1.204);
                bleed=g*pressure/v;
                derivative+=g*(.5+.5/(v*v))/v;
                if(w->typ==1 && fabs(pressure)>2600.){
                    bleed+=copysign((fabs(pressure)-2600.)/4.e5,pressure);
                    derivative+=1./4.e5;
                }
                balance=(pressure-w->plenum)*C-source+pressure*Y+sum+bleed;
                if(fabs(balance)<1.e-13||pass==4)break;
                pressure-=balance/derivative;
            }
            if(!isfinite(pressure)||fabs(pressure)>20000.)return t+1;
            w->plenum=pressure;w->feed=source-Y*pressure;
            err=fmax(err,fabs(balance));
            double energy=0,motion=0,work=0,diss=0,baffle=0;
            for(int i=0;i<w->n;i++){
                Duct *d=w->duct+i;
                d->q=d->next;d->p=d->dp;
                for(int j=0;j<w->nr;j++){
                    int k=i*w->nr+j;
                    Tongue *s=w->foil+k;
                    double mid=s->a+s->b*d->p;
                    s->v=2*mid-s->v;
                    s->x+=h*mid;
                    if(fabs(s->x)>.009||!isfinite(s->x))return t+1;
                    energy+=.5*(s->m*s->v*s->v+s->k*s->x*s->x);
                    /* With a shut pallet, a tongue still pumps its exposed face.
                       Crossfade from port flux to displaced air. No second jet. */
                    baffle+=(1.-d->opening)*mid*s->area;
                    motion=fmax(motion,fabs(s->v));
                    work+=h*mid*(s->area*d->p)*(w->typ==1?.002+.998*s->flap:1.);
                    diss+=h*s->r*mid*mid;
                    if(step==ns){
                        double *r=reed+k*STATS;
                        r[0]=s->x;r[1]=s->v;r[2]=s->gap-s->orient*s->x;
                        r[3]=s->g*copysign(sqrt(fabs(d->p)),d->p);r[4]=s->flap;
                        r[5]=.5*(s->m*s->v*s->v+s->k*s->x*s->x);
                    }
                }
                if(step==ns){
                    ports[4*i]=d->q;ports[4*i+1]=d->p;ports[4*i+2]=d->opening;ports[4*i+3]=d->jet;
                }
            }
            peak=fmax(peak,motion);
            out[9]+=work;out[10]+=diss;
            double acoustic=1.204*(sum+baffle-w->oldq)/(12.566370614359*h);
            w->oldq=sum+baffle;
            double beta=h/(h+1./(2.*3.14159265*15800.));
            w->lp+=beta*(acoustic-w->lp);w->lp2+=beta*(w->lp-w->lp2);
            if(step%w->sub==0)*pcm++=w->lp2;
            if(step==ns){
                out[0]=pressure;out[1]=peak;out[2]=w->feed;out[3]=sum;out[4]=bleed;
                out[5]=err;out[6]=energy;out[7]=w->pos;out[8]=w->face*pressure;
            }
        }
    }
    return 0;
}
