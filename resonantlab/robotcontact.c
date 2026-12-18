/* Coupled six-string instrument driven only by continuous Cartesian arm trajectories.
   SI internally. Z is positive toward the viewer, string q positive inward.
   Contact geometry is refreshed at 2.4 kHz and forces integrate at 48 kHz.
   Input per slide: (x,y,z) of the unloaded tool surface, in mm.
   There is no score, prescribed frequency, force, sample or trigger table here. */
#include <math.h>
#include <string.h>
#define M 42
#define B 101
#define F 48000.
#define DT (1./F)
#define STEP 20
#define PI 3.14159265358979323846
#define NUT .647909716
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
typedef struct {
    double m,ei,t,d,r,l,full,inv,down,dx,px,dd,hold,pad,hnode;
    double q[M],u[M],a[M],k[M],loss[M],b[M],shape[M],p[M],touch[M];
    int fret,digit;
} String;
static const double diam[]={.001346,.001067,.000813,.000610,.000406,.000305};

static double gap(int j,double x){ return .0118475+diam[j]-.006*x/NUT; }
static double track(int j,double x){return (2.5-j)*(.0108-.0036*x/NUT);}

static void rebase(String*s,int f,double l){
    double mass=s->m*l*.5;
    s->inv=1./sqrt(mass);
    s->l=l;s->fret=f;s->px=-1.;s->hold=0.;
    s->down=f? .0118475-.00494-.006*l/s->full:0.;
    for(int i=0;i<M;i++){
        double n=(i+1)*PI,k=n/l,w=k*sqrt((s->t+s->ei*k*k)/s->m);
        double c=2*F*sin(.5*fmin(w,2*PI*16000)/F);
        s->k[i]=c*c;s->b[i]=2*sqrt(mass)/n;
        s->loss[i]=s->d+s->r*pow(w/(2*PI*1000),2)+fmax(0.,w/(2*PI)-12000)*.32;
        s->shape[i]=s->inv*exp(-.5*k*k*1.14e-6)*fmin(1.,fmax(0.,(15800-w/(2*PI))/3000.));
    }
}
static void patch(String*s,double x){
    if(fabs(s->px-x)<.000125)return;
    s->px=x;
    for(int i=0;i<M;i++)s->p[i]=s->shape[i]*sin((i+1)*PI*x/s->l);
}
static void damp(String*s,double x,double loss){
    if(loss<=0)return;
    for(int i=0;i<M;i++){
        double k=sin((i+1)*PI*x/s->l);
        s->touch[i]=loss*k*k;
    }
}
void actuate(int blocks,const float*drive,const double*cfg,const double*body,
           float*pcm,float*state,float*tr,float*delta,int flags){
    String str[6]={0};
    double r[13]={0},v[13]={0},q[B]={0},u[B]={0},ab[B],roots[21]={0};
    double y[6]={0},vel[6]={0},bf[6]={0};
    const double *kb=body,*db=kb+B,*rad=db+B,*hit=rad+B,*b=hit+B;
    for(int j=0;j<6;j++){
        String*s=str+j;const double*c=cfg+6*j;
        s->m=c[0];s->ei=c[1];s->t=c[2];s->d=c[3];s->r=c[4];s->full=c[5];
        rebase(s,0,s->full);
    }
    for(int i=0;i<=20;i++)roots[i]=NUT*pow(2.,-i/12.);
    for(int z=0;z<blocks;z++){
        float*out=tr+z*6*8;
        const float*h=drive+z*39;
        double held[13]={0},dz[13],pos[13];
        for(int i=0;i<13;i++){
            delta[13*z+i]=r[i];pos[i]=h[3*i+2]*.001;
            dz[i]=(h[3*i+41]-h[3*i+2])*.001/STEP;
        }
        for(int j=0;j<6;j++){
            String*s=str+j;int best=0,ld=-1;
            double preload=0,nodal=0,lc=0,approach=0;
            /* Quasi-static two-span string under each fretting pad. The
               segment must physically reach a crown to close that stop. */
            if(!(flags&1))for(int i=j;i<=j;i++){
                const float*a=h+3*i;double x=a[0]*.001;
                if(x<roots[20] || x>=NUT-.002 || pos[i]+r[i]>.0115)continue;
                double miss=fabs(track(j,x)-.001*a[1]);
                if(miss>.0018)continue;
                double pen=gap(j,x)-pos[i]-r[i]-miss*miss/.009;
                if(pen<=0)continue;
                int f=1;while(f<20 && roots[f]>x)f++;
                double crown=roots[f],height=(gap(j,crown)-diam[j]-.00494)*x/crown;
                double ks=s->t*(1./x+1./(NUT-x));
                double compression=pen/(1.+ks/9600.);
                double force=ks*fmin(height,compression)+fmax(0,compression-height)*2600.;
                held[i]+=force;
                if(compression>=height*(f==s->fret?.946:1.) && f>=best){
                    preload=force;best=f;ld=i;approach=fmax(0,-dz[i]*F-v[i]);
                } else if(best==0){
                    nodal=x;lc=fmax(lc,force);ld=i;
                }
            }
            if(best!=s->fret){
                /* Inelastic seating, dissipate unresolved high modes at a stop change.
                   The residual modal state is retained, slide carries more energy. */
                double keep=best && s->fret && ld==s->digit?.905:.105;
                double speed=best?fmin(1.8,approach):0.;
                for(int i=0;i<M;i++){
                    s->q[i]*=keep;s->u[i]*=keep;
                    /* Only work done by the moving fretting plunger injects hammer energy. */
                    if(speed>0)s->u[i]+=speed*.095*sin((i+1)*PI*.949)*exp(-.052*i)/s->inv;
                }
                rebase(s,best,s->full*roots[best]/NUT);
                out[j*8+6]=speed;
            }
            s->digit=ld;
            out[j*8]=best;out[j*8+1]=preload+lc;out[j*8+2]=ld;
            for(int i=0;i<M;i++)s->touch[i]=0.;
            if(lc>0)damp(s,nodal,fmin(1150.,lc*3900.));
            /* Travel limits constrain each right slide to its own string lane.
               The profiled edge glides off the string as the micro-slide rolls. */
            int i=6+j;
            const float*a=h+3*i;
            double x=a[0]*.001,miss=.001*a[1]-track(j,x);
            s->pad=-1;s->dx=0.;
            if(!(flags&2) && pos[i]<.016 && x>=.008 && x<s->l-.003 && fabs(miss)<.0022){
                double base=gap(j,x)-s->down*x/s->l;
                double dy=.001*a[40]-track(j,x);
                s->dd=base-pos[i]-miss*miss/.0028;
                s->dx=-dz[i]-(dy*dy-miss*miss)/(.0028*STEP);
                s->pad=i;
                patch(s,x);
                /* A flat tap centered on the 1/2-length harmonic node straddles
                   that node. The metal edge injects energy off the node and the
                   soft pad engages the node as it rebounds. */
                if(fabs(x-.5*s->l)<.0018 && s->dd>0 && fabs(miss)<.00015){
                    s->hold=.041;s->hnode=x;
                    patch(s,x-.00174);
                } else if(s->dd>.0011 && fabs(miss)<.00015 && -dz[i]*F>.72){
                    s->hold=-.063;
                }
            }
            if(s->hold>0){
                damp(s,s->hnode,1050.);
                s->hold=fmax(0,s->hold-STEP*DT);
            }else if(s->hold<0){
                for(int i=0;i<M;i++)s->touch[i]=425.;
                s->hold=fmin(0,s->hold+STEP*DT);
            }
        }
        for(int sub=0;sub<STEP;sub++){
            int sample=z*STEP+sub;
            double pressure[13],tap=0.;
            memcpy(pressure,held,sizeof(pressure));
            /* Percussion plunger against solid soundboard, outside the sound hole. */
            if(!(flags&2) && h[36]>-70 && h[36]<220 && h[37]<-49.5){
                double d=-pos[12]-sub*dz[12]-r[12];
                if(d>0){
                    double surface=0;for(int i=0;i<B;i++)surface+=hit[i]*q[i];
                    tap=fmax(0.,d-surface)*4600.;
                    pressure[12]+=tap;out[7]=fmax(out[7],tap);
                }
            }
            for(int j=0;j<6;j++){
                String*s=str+j;double force=0.;
                int id=(int)s->pad;double bl=1.-s->px/s->l;
                if(id>=0){
                    double a=bl*y[j],speed=bl*vel[j];
                    for(int i=0;i<M;i++){
                        a+=s->q[i]*s->p[i];speed+=s->u[i]*s->p[i];
                    }
                    double squeeze=s->dd+sub*s->dx-r[id]-a;
                    if(squeeze>0){
                        double closing=F*s->dx-v[id]-speed;
                        force=2650.*squeeze*fmin(1.9,fmax(.02,1.+.24*closing));
                        pressure[id]+=force;
                        float*o=out+j*8;
                        if(force>o[3]){o[3]=force;o[4]=id-6;}
                        o[5]+=force*DT;
                    }
                }
                double reaction=bl*force-s->t/s->l*y[j];
                for(int i=0;i<M;i++){
                    double a=s->p[i]*force-s->k[i]*s->q[i]-(s->loss[i]+s->touch[i])*s->u[i];
                    s->a[i]=a;reaction-=s->b[i]*a;
                }
                bf[j]=reaction;
            }
            double sound=0;
            for(int i=0;i<B;i++){
                double acc=hit[i]*tap-kb[i]*q[i]-db[i]*u[i];
                for(int j=0;j<6;j++)acc+=b[j*B+i]*bf[j];
                ab[i]=acc;u[i]+=DT*acc;q[i]+=DT*u[i];sound+=rad[i]*acc;
            }
            pcm[2*sample]=sound;
            pcm[2*sample+1]=bf[0]+bf[1]+bf[2]+bf[3]+bf[4]+bf[5]+.37*tap;
            for(int j=0;j<6;j++){
                String*s=str+j;
                double acc=0;
                for(int i=0;i<B;i++)acc+=b[j*B+i]*ab[i];
                vel[j]+=DT*acc;y[j]+=DT*vel[j];
                for(int i=0;i<M;i++){
                    s->u[i]+=DT*(s->a[i]-s->b[i]*acc);
                    s->q[i]+=DT*s->u[i];
                }
                if(sample%800==0){
                    float*row=state+(sample/800*6+j)*(M+2);
                    row[0]=s->l;row[1]=-y[j];
                    for(int i=0;i<M;i++)row[2+i]=-s->q[i]*s->inv;
                }
            }
            if(!(flags&4))for(int i=0;i<13;i++){
                double k=i<6?13800.:5200.,loss=i<6?16.:8.5;
                v[i]+=DT*(pressure[i]-k*r[i]-loss*v[i])/(i<6?.009:.005);
                r[i]+=DT*v[i];
            }
        }
    }
}
