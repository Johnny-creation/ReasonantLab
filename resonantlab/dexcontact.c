/* Coupled six-string instrument driven only by continuous hand trajectories.
   SI internally. Z is positive toward the viewer, string q positive inward.
   Contact geometry is refreshed at 2.4 kHz and forces integrate at 48 kHz.
   Input: (tip x,y,z in mm, pad span, pad posture) for 10 articulated digits.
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
    double m,ei,t,d,r,l,full,inv,down,dx,px,dd,hold,pad;
    double q[M],u[M],a[M],k[M],loss[M],b[M],shape[M],p[M],touch[M];
    int fret,digit;
} String;
static const double diam[]={.001346,.001067,.000813,.000610,.000406,.000305};
static const double radius[]={.0058,.00515,.00515,.00495,.0045};
static double gap(int j,double x){ return .0118475+diam[j]-.006*x/NUT; }
static double track(int j,double x){return (2.5-j)*(.0108-.0036*x/NUT);}
static double diff(double y,double y0,double y1){return MAX(0.,MAX(y0-y,y-y1));}
static void rebase(String*s,int f,double l){
    double mass=s->m*l*.5;
    s->inv=1./sqrt(mass);
    s->l=l;s->fret=f;s->px=-1.;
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
void hands(int blocks,const float*drive,const double*cfg,const double*body,
           float*pcm,float*state,float*tr,float*delta,int flags){
    String str[6]={0};
    double r[10]={0},v[10]={0},q[B]={0},u[B]={0},ab[B],roots[21]={0};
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
        const float*h=drive+z*50;
        double held[10]={0},dz[10],pos[10];
        for(int i=0;i<10;i++){
            delta[10*z+i]=r[i];pos[i]=h[5*i+2]*.001-radius[i%5];
            dz[i]=(h[5*i+52]-h[5*i+2])*.001/STEP;
        }
        for(int j=0;j<6;j++){
            String*s=str+j;int best=0,ld=0;
            double preload=0,nodal=0,lc=0,approach=0;
            /* Quasi-static two-span string under each fretting pad. The
               segment must physically reach a crown to close that stop. */
            if(!(flags&1))for(int i=1;i<=4;i++){
                const float*a=h+5*i;double x=a[0]*.001;
                if(x<roots[20] || x>=NUT-.002 || pos[i]+r[i]>.0115)continue;
                double miss=diff(track(j,x),.001*(a[1]-a[3]),.001*a[1]);
                if(miss>.0046)continue;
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
                    /* Only work done by the moving left finger injects hammer energy. */
                    if(speed>0)s->u[i]+=speed*.095*sin((i+1)*PI*.949)*exp(-.052*i)/s->inv;
                }
                rebase(s,best,s->full*roots[best]/NUT);
                out[j*8+6]=speed;
            }
            s->digit=ld;
            out[j*8]=best;out[j*8+1]=preload+lc;out[j*8+2]=ld;
            for(int i=0;i<M;i++)s->touch[i]=0.;
            if(lc>0)damp(s,nodal,fmin(1150.,lc*3900.));
            /* Locate the nearest moving right nail/pad in 3D. An extended
               index or a moving nail can contact multiple strings. */
            int which=-1;double deepest=-.0035;
            s->dx=0.;
            if(!(flags&2))for(int i=5;i<10;i++){
                const float*a=h+i*5;double x=a[0]*.001;
                if(pos[i]>.016 || x<.008 || x>=s->l-.003)continue;
                double miss=diff(track(j,x),.001*a[1],.001*(a[1]+a[3]));
                if(miss>.005)continue;
                double base=gap(j,x)-s->down*x/s->l;
                double pen=base-pos[i]-miss*miss/.0069;
                if(pen>deepest){
                    deepest=pen;which=i;
                    double dy=diff(track(j,x),.001*a[51],.001*(a[51]+a[53]));
                    s->dx=-dz[i]-(dy*dy-miss*miss)/(.0069*STEP);
                }
            }
            s->pad=which;s->dd=deepest;
            if(which>=0){
                const float*a=h+5*which;double x=a[0]*.001;
                int kind=(int)(a[4]+.5);
                /* At a flat index strike the nail edge loads one side of the
                   node while a lighter strip of the pad damps the node. */
                if(kind==1 && deepest>0){
                    s->hold=.047;
                    s->pad=which;
                    s->px=-1.;
                }
                patch(s,x-(kind==1?.014:0));
                if(kind==2 && deepest>.00005)s->hold=-.051;
            }
            if(s->hold>0){
                damp(s,s->px+.014,910.);
                s->hold=fmax(0,s->hold-STEP*DT);
            }else if(s->hold<0){
                for(int i=0;i<M;i++)s->touch[i]=398.;
                s->hold=fmin(0,s->hold+STEP*DT);
            }
        }
        for(int sub=0;sub<STEP;sub++){
            int sample=z*STEP+sub;
            double pressure[10],tap=0.;
            memcpy(pressure,held,sizeof(pressure));
            /* Little finger against solid soundboard, outside the sound hole. */
            if(!(flags&2) && h[45]>-70 && h[45]<220 && h[46]<-49.5){
                double d=-pos[9]-sub*dz[9]-r[9];
                if(d>0){
                    double surface=0;for(int i=0;i<B;i++)surface+=hit[i]*q[i];
                    tap=fmax(0.,d-surface)*4600.;
                    pressure[9]+=tap;out[7]=fmax(out[7],tap);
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
                        if(force>o[3]){o[3]=force;o[4]=id-5;}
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
            if(!(flags&4))for(int i=1;i<10;i++){
                double k=i<5?13800.:5200.,loss=i<5?16.:8.5;
                v[i]+=DT*(pressure[i]-k*r[i]-loss*v[i])/(i<5?.009:.005);
                r[i]+=DT*v[i];
            }
        }
    }
}
