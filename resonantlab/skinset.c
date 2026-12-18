/* Modal heads and cavity, resolved tool and loose jingle contacts. SI. */
#include <math.h>
#include <string.h>
#define PI 3.141592653589793
#define MAXN 128
#define NR 26
#define NT 48
#define ND 32
#define J 3
#define JS 23
static double dot(const double *a,const double *b,int n){
    double s=0.;for(int i=0;i<n;i++)s+=a[i]*b[i];return s;
}
static void kick(double *v,const double *phi,double k,int n){
    for(int i=0;i<n;i++)v[i]+=k*phi[i];
}
static double blend(double a,double b,double f){return a+(b-a)*f;}
static double contact(double depth,double closing,double K,double loss,double inv,double dt){
    if(depth<=0.)return 0.;
    double b=loss+dt*K;
    return fmax(0.,(K*depth+b*closing)/(1.+dt*b*inv));
}
static void field(const double *map,double r,double a,double *p,int n){
    double x=a*NT/(2*PI),y=fmin(r,1.)*NR;
    x-=floor(x/NT)*NT;
    int i=(int)fmin(x,NT-1),l=(i+1)%NT,j=(int)fmin(y,NR-1);
    const double *a0=map+n*(j*NT+i),*a1=map+n*(j*NT+l);
    for(int k=0;k<n;k++)p[k]=blend(blend(a0[k],a1[k],x-i),blend(a0[k+n*NT],a1[k+n*NT],x-i),y-j);
}
static double vel(int d,const double *data,const double *v,const double *speed){
    return speed[d]+dot(data+d*JS+2,v+J*d,J);
}
static void apply(int d,double J0,const double *data,double *v,double *speed){
    speed[d]+=J0*data[d*JS];
    kick(v+J*d,data+d*JS+2,J0,J);
}
/* Each of 16 pins has two discs translating along the pin. Bulk motion
   and three annular flexural modes are driven by the same signed impulse. */
static double jingle(int n,const double *data,const double *frame,double z,double inv,
                      double *v,double dt,double *state,double *log,double *frameJ){
    double *x=state,*s=x+ND,*q=s+ND,*w=q+ND*J,*held=w+ND*J;
    double pressure=0.,vf=dot(frame,v,n);
    for(int d=0;d<ND;d+=2){
        int pair=d/2;
        double pairgap=.0011+.00017*(pair%3);
        double bound=.003+.00028*(pair%4);
        double pos[2];
        for(int j=0;j<2;j++){
            int i=d+j;
            pos[j]=x[i]+dot(data+i*JS+2,q+J*i,J);
            double sign=j?1.:-1.;
            double depth=sign*(pos[j]-z)-bound;
            double F=contact(depth,sign*(vel(i,data,w,s)-vf),9.2e4,.84,data[i*JS+1]+inv,dt);
            if(F>0.){
                if(!held[i])log[0]+=1.;
                apply(i,-sign*F*dt,data,w,s);
                *frameJ+=sign*F*dt;
                vf+=sign*F*dt*inv;
                log[2]=fmax(log[2],F);
            }
            held[i]=(F>0.);
        }
        double F=contact(pos[0]-pos[1]-pairgap,vel(d,data,w,s)-vel(d+1,data,w,s),
                         1.87e5,.64,data[d*JS+1]+data[(d+1)*JS+1],dt);
        if(F>0.){
            if(!held[ND+pair])log[1]+=1.;
            apply(d,-F*dt,data,w,s);
            apply(d+1,F*dt,data,w,s);
            log[3]=fmax(log[3],F);
        }
        held[ND+pair]=(F>0.);
    }
    kick(v,frame,*frameJ,n);
    for(int i=0;i<ND;i++){
        x[i]+=dt*s[i];
        const double *a=data+i*JS;
        for(int k=0;k<J;k++){
            int ix=J*i+k;
            double old=q[ix],mom=w[ix]*a[14+k];
            q[ix]=old*a[5+k]+mom*a[8+k];
            w[ix]=mom*a[5+k]-old*a[11+k];
            pressure+=a[17+k]*q[ix];
        }
    }
    return pressure;
}
int step(int ticks,const double *u,const double *p,const double *mode,const double *grid,
         const double *discs,double *state,double *audio,double *out){
    int kind=p[0],os=p[1],n=p[2],bells=kind==4 && p[14]>0.;
    if(kind<0||kind>4||os<1||os>8||n<1||n>MAXN)return -1;
    int hammers=(kind==1||kind==4)?1:2;
    const double dt=1./(48000.*os),L=.205,angle0=-.38;
    const double *frame=mode+5*n,*pressure=mode+6*n,*air=mode+7*n;
    double inv=dot(frame,frame,n);
    const double *rear=grid+NT*(NR+1)*n;
    double *q=state,*v=q+n,*tip=v+n,*speed=tip+2,*loose=speed+2;
    double material[MAXN],prior[MAXN],back[MAXN];
    field(rear,.34,-.83,back,n);
    for(int i=0;i<ticks;i++,u+=8,out+=2*n+24+(kind==4?ND:0)){
        double hit[2]={0.},peak[2]={0.},pad=0.,padpeak=0.,damp=0.,shake=0.;
        double events[4]={0.},impact=0.,duration=0.;
        for(int j=0;j<20;j++){
            double signal=0.;
            for(int k=0;k<os;k++){
                double a=(j*os+k+.5)/(20*os),cmd[8];
                for(int h=0;h<8;h++)cmd[h]=blend(u[h],u[h+8],a);
                memcpy(prior,v,n*sizeof(double));
                double z=dot(frame,q,n);
                if(kind==4){
                    double F=p[13]*cmd[7];
                    kick(v,frame,dt*F,n);
                    shake+=(F-p[13]*z)*dt;
                }
                for(int h=0;h<hammers;h++){
                    double r=cmd[3*h],theta=cmd[3*h+1],target=cmd[3*h+2];
                    double arm=1.,head=tip[h],mass=p[4];
                    if(kind==1){
                        /* Pedal command rotates the beater around its axle.
                           Resolve the normal contact through its Jacobian. */
                        arm=L*cos(angle0+tip[h]);
                        head=L*(sin(angle0+tip[h])-sin(angle0));
                        r=fabs(r+L*(cos(angle0+tip[h])-cos(angle0))/p[3]);
                        target/=L;
                    }
                    speed[h]+=dt*(p[5]*(target-tip[h])-p[6]*speed[h])/mass;
                    if(r<1.){
                        field(grid,r,theta,material,n);
                        double depth=head-p[7]-dot(material,q,n);
                        if(depth>0.){
                            double closing=arm*speed[h]-dot(material,v,n);
                            double K=p[8]*sqrt(depth);
                            double F=contact(depth,closing,K,p[9],arm*arm/mass+dot(material,material,n),dt);
                            speed[h]-=F*arm*dt/mass;
                            kick(v,material,F*dt,n);
                            hit[h]+=F*dt;
                            peak[h]=fmax(peak[h],F);
                            if(F>0.)duration+=dt;
                        }
                    }
                    tip[h]+=dt*speed[h];
                }
                if(cmd[6]>0.){
                    double pos=dot(back,q,n),vel=dot(back,v,n);
                    double depth=cmd[6]-p[10]-pos;
                    double F=contact(depth,-vel,p[11],p[12],dot(back,back,n),dt);
                    if(F>0.){
                        kick(v,back,F*dt,n);
                        pad+=F*dt;padpeak=fmax(padpeak,F);
                        damp+=p[12]*dt*vel*vel;
                    }
                }
                double J0=0.;
                if(bells)signal+=jingle(n,discs,frame,z,inv,v,dt,loose,events,&J0);
                impact+=J0;
                for(int l=0;l<n;l++){
                    double old=q[l],mom=v[l]*mode[4*n+l];
                    q[l]=mode[n+l]*old+mode[2*n+l]*mom;
                    v[l]=mode[n+l]*mom-mode[3*n+l]*old;
                    signal+=pressure[l]*(v[l]-prior[l])/dt;
                }
            }
            *audio++=signal/os;
        }
        double energy=0.,discE=0.;
        for(int l=0;l<n;l++){
            double w=mode[l]*q[l];
            energy+=.5*(w*w+v[l]*v[l]);
        }
        double center=dot(frame,q,n);
        if(kind==4){
            double *s=loose+ND,*disp=s+ND,*vel=disp+ND*J;
            for(int d=0;d<ND;d++){
                const double *a=discs+d*JS;
                discE+=.5*s[d]*s[d]/a[0];
                for(int j=0;j<J;j++){
                    int z=J*d+j;
                    double w=a[20+j]*disp[z];
                    discE+=.5*(w*w+vel[z]*vel[z]);
                }
                out[24+2*n+d]=bells?loose[d]-center:0.;
            }
        }
        if(!(energy+discE<500. && fabs(center)<.15))return i+1;
        for(int h=0;h<2;h++){
            out[h]=-hit[h]*2400.;out[4+h]=peak[h];
            out[6+h]=kind==1?L*(sin(angle0+tip[h])-sin(angle0)):tip[h];
            out[8+h]=speed[h];
        }
        out[2]=-pad*2400.;out[3]=-shake*2400.;out[10]=padpeak;out[11]=damp;
        out[12]=dot(air,q,n);out[13]=center;out[14]=energy;out[15]=discE;
        memcpy(out+16,events,sizeof(events));out[20]=impact*2400.;out[21]=duration;
        out[22]=kind==1?tip[0]:0.;out[23]=energy+discE;
        memcpy(out+24,q,2*n*sizeof(double));
    }
    return 0;
}
