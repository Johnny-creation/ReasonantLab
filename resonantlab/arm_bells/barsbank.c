/* Energy-normalized Rayleigh plate and capped pipe oscillators.
   Quasi-static mouth coupling uses an orthogonal two-port rotation.
   Input is continuous grip position and actuator controls. */
#include <math.h>
#include <string.h>
#define M 16
#define B 13
#define PI 3.141592653589793
#define MAP (49*9*B)
#define COL 8
#define COEFF (M*8)
static double clamp(double x,double a,double b){return fmax(a,fmin(b,x));}
static double blend(double a,double b,double f){return a+f*(b-a);}
int step(int ticks,const double *u,const double *cfg,const double *rack,
         const double *shape,const double *modes,double *state,double *audio,double *out){
    const int kind=cfg[0],n=cfg[1],os=cfg[2];
    if(n<1||n>60||kind<0||kind>2||os<1||os>8)return -1;
    const double dt=1./(48000.*os),r=cfg[3],mass=cfg[4],drive=cfg[5],drag=cfg[6],h=cfg[7];
    double *q=state,*v=q+n*M,*on=v+n*M,*tip=on+n,*vel=tip+2,*angle=vel+2;
    double *rate=angle+1,*ap=angle+2,*felt=angle+3;
    for(int i=0;i<ticks;i++,u+=10,out+=n+18){
        out[16+n]=out[17+n]=-1.;
        double peak[2]={0.},sum[2]={0.},muted=0.;
        for(int j=0;j<20;j++){
            double pressure=0.;
            for(int k=0;k<os;k++){
                double a=(j*os+k+.5)/(20*os),p[10];
                for(int l=0;l<10;l++)p[l]=blend(u[l],u[10+l],a);
                *rate+=dt*22.*(p[8]*(2*PI/60)-*rate);
                *angle+=dt*(*rate);
                *ap=(1.-p[9])*(kind==2 ? 1.-.958*fabs(sin(*angle)):1.);
                *felt+=dt*97.*(p[7]-*felt);
                for(int l=0;l<2;l++){
                    double grip=p[l*3+2];
                    vel[l]+=dt/mass*(drive*(grip-tip[l])-drag*vel[l]);
                    for(int e=0;e<n;e++){
                        const double *b=rack+e*COL;
                        double x=p[l*3]-b[0],y=p[l*3+1]-b[1],dx=fmax(0.,fabs(x)-.5*b[3]),
                               dy=fmax(0.,fabs(y)-.5*b[4]),d2=r*r-dx*dx-dy*dy;
                        if(d2<=0.)continue;
                        double cx=8*clamp(.5+x/b[3],0.,1.),cy=48*clamp(.5+y/b[4],0.,1.);
                        int row=(int)fmin(47.,cy),col=(int)fmin(7.,cx);
                        const double *z=shape+e*MAP+(9*row+col)*B;
                        const double *mode=modes+COEFF*e;
                        double ph[B],disp=0.,speed=0.,inv=1./mass;
                        for(int w=0;w<B;w++){
                            ph[w]=blend(blend(z[w],z[w+B],cx-col),blend(z[w+9*B],z[w+10*B],cx-col),cy-row)*mode[w+7*M];
                            disp+=ph[w]*q[e*M+w]*mode[4*M+w];
                            speed+=ph[w]*v[e*M+w]; inv+=ph[w]*ph[w];
                        }
                        double depth=tip[l]-(h-b[2])+sqrt(d2)-disp;
                        if(depth<=0.)continue;
                        /* Hertzian compression with local viscous loss and
                           implicit normal mobility, including the tool. */
                        double stiff=cfg[8]*exp(p[6]*cfg[9])*sqrt(depth);
                        double drag_contact=stiff*(.000022+dt);
                        double F=fmax(0.,(depth*stiff+drag_contact*(vel[l]-speed))/
                                           (1.+dt*drag_contact*inv));
                        if(F>0.){
                            on[e]=1.;
                            if(out[16+n+l]!=-1.&&out[16+n+l]!=e)out[16+n+l]=-2.;else out[16+n+l]=e;
                            vel[l]-=dt*F/mass;
                            for(int w=0;w<B;w++)v[e*M+w]+=dt*F*ph[w];
                            peak[l]=fmax(peak[l],F);
                            sum[l]+=dt*F;
                        }
                    }
                    tip[l]+=dt*vel[l];
                }
                for(int e=0;e<n;e++)if(on[e]){
                    const double *s=modes+COEFF*e;
                    double *x=q+e*M,*y=v+e*M;
                    double bend=0.,air=0.,pad=0.,inv=0.;
                    for(int w=0;w<B;w++){
                        bend+=s[w+5*M]*y[w];
                        pad+=s[w+6*M]*y[w];
                        inv+=s[w+6*M]*s[w+6*M];
                    }
                    for(int w=B;w<M;w++)air+=s[w+5*M]*x[w];
                    /* Cayley update of skew pressure/velocity exchange. */
                    double f=.5*dt*rack[COL*e+5]*(*ap)*cfg[10];
                    double cb=2*f*(air-f*bend)/(1.+f*f);
                    double ca=-2*f*(bend+f*air)/(1.+f*f);
                    for(int w=B;w<M;w++)x[w]+=ca*s[w+5*M];
                    for(int w=0;w<B;w++){
                        y[w]+=cb*s[w+5*M];
                        pad+=cb*s[w+5*M]*s[w+6*M];
                    }
                    double damping=dt*cfg[11]*(*felt);
                    double imp=damping*pad/(1.+damping*inv);
                    muted+=imp*(pad-.5*imp*inv);
                    for(int w=0;w<B;w++)y[w]-=imp*s[w+6*M];
                    for(int w=0;w<M;w++){
                        double old=x[w],momentum=y[w]*s[w+3*M];
                        x[w]=old*s[w+M]+momentum*s[w+2*M];
                        y[w]=momentum*s[w+M]-old*s[w+2*M];
                        pressure+=x[w]*s[w]*(w<B?1.:*ap);
                    }
                }
            }
            *audio++=pressure/os;
        }
        double solid=0.,air=0.;
        for(int e=0;e<n;e++){
            double center=0.;
            const double *s=modes+COEFF*e;
            for(int w=0;w<M;w++){
                double energy=.5*(q[e*M+w]*q[e*M+w]+v[e*M+w]*v[e*M+w]);
                if(w<B){
                    solid+=energy;
                    center+=q[e*M+w]*s[4*M+w]*shape[e*MAP+(24*9+4)*B+w];
                }else air+=energy;
            }
            out[16+e]=center;
        }
        if(!(solid+air<1000.))return i+1;
        for(int l=0;l<2;l++){
            out[l]=-2400*sum[l];out[2+l]=peak[l];out[4+l]=tip[l];out[6+l]=vel[l];
        }
        out[8]=solid;out[9]=air;out[10]=*ap;out[11]=*angle;
        out[12]=*rate*60./(2*PI);out[13]=*felt;out[14]=muted;out[15]=solid+air;
    }
    return 0;
}
