/* Axisymmetric bronze shell reductions with paired rim impulses.
   Coordinate q is positive outward from each playing face. */
#include <math.h>
#include <string.h>
#define M 64
#define P 40
#define NT 80
#define NR 32
#define MAP ((NR+1)*NT*M)
#define RIMS 16
#define PI 3.141592653589793
#define COL 10
static double clamp(double x,double a,double b){return fmax(a,fmin(b,x));}
static double mix(double x,double y,double c){return x+c*(y-x);}
static double dot(const double *a,const double *b){
    double v=0.;for(int i=0;i<M;i++)v+=a[i]*b[i];return v;
}
static void point(const double *table,double r,double angle,double *result){
    double x=angle*(NT/(2*PI)),y=NR*clamp(r,0.,1.);
    x-=NT*floor(x/NT);
    int b=(int)fmin(y,NR-1),a=(int)fmin(x,NT-1);
    int al=(a+1)%NT;
    for(int i=0;i<M;i++)result[i]=mix(
        mix(table[(b*NT+a)*M+i],table[(b*NT+al)*M+i],x-a),
        mix(table[((b+1)*NT+a)*M+i],table[((b+1)*NT+al)*M+i],x-a),y-b);
}
/* Transpose once per block to evaluate independent patches in SIMD.
   The modal accumulation sequence in each patch and the order of the
   velocity kicks are unchanged. A trailing all-zero basis has no work. */
typedef struct {
    double field[M][3*P];
    int used;
} Fields;
static void prepare(Fields *t,const double *patch){
    int used=0;
    for(int i=0;i<M;i++){
        for(int j=0;j<P;j++){
            const double *p=patch+j*(3*M+1)+i;
            for(int h=0;h<3;h++){
                double value=p[h*M];
                t->field[i][P*h+j]=value;
                if(value!=0.)used=i+1;
            }
        }
    }
    t->used=used;
}
static inline void nonlinear(const double *restrict patch,const Fields *restrict t,
                        const double *restrict q,double *restrict v,double dt,double scale){
    if(scale==0.)return;
    double proj[3*P]={0.};
    for(int i=0;i<t->used;i++){
        const double *c=t->field[i];
        for(int j=0;j<3*P;j++)proj[j]+=c[j]*q[i];
    }
    for(int j=0;j<P;j++,patch+=3*M+1){
        double a=proj[j],x=proj[j+P],y=proj[j+2*P];
        double b=.5*(x*x+y*y),c=patch[3*M]*scale;
        for(int i=0;i<t->used;i++)v[i]-=dt*c*(b*patch[i]+(a+b)*(x*patch[M+i]+y*patch[2*M+i]));
    }
}
/* One observation per control tick, retaining the canonical scalar
   reduction order independently of the audio-rate vector projection. */
static double reference_energy(const double *patch,const double *q,double scale){
    if(scale==0.)return 0.;
    double energy=0.;
    for(int j=0;j<P;j++,patch+=3*M+1){
        double a=dot(patch,q),x=dot(patch+M,q),y=dot(patch+2*M,q);
        double b=.5*(x*x+y*y),c=patch[3*M]*scale;
        energy+=c*b*(a+.5*b);
    }
    return energy;
}
static double force(double gap,double closing,double inv,double K,double C,double dt){
    if(gap<=0.)return 0.;
    double den=C+dt*K;
    return fmax(0.,(K*gap+den*closing)/(1.+dt*den*inv));
}
int step(int ticks,const double *u,const double *p,const double *table,const double *modes,
         const double *patch,double *state,double *audio,double *out){
    int kind=p[0],n=(kind>=2?2:1),os=p[1];
    if(kind<0||kind>3||os<1||os>8)return -1;
    double dt=1./(48000*os),R=p[2],hole=p[3],gap=p[4],scale=p[5],dt_tip=p[6];
    double im[2]={kind>=2?1./p[7]:0.,kind==2?1./p[8]:0.};
    double ii[2]={3.7*im[0]/(R*R),3.7*im[1]/(R*R)};
    double *q=state,*v=q+n*M,*h=v+n*M,*hv=h+1,*drop=hv+1,*speed=drop+2;
    double *tilt=speed+2,*spin=tilt+2,*persist=spin+2;
    Fields field[2];
    for(int s=0;s<n;s++)prepare(field+s,patch+P*s*(3*M+1));
    double at[RIMS],mobility[RIMS],inv_rim[RIMS],basis[2*M][RIMS];
    if(n==2){
        for(int j0=0;j0<RIMS;j0++){
            int j1=(j0*7)%RIMS;
            const double *a=table+(NR*NT+j1*(NT/RIMS))*M;
            const double *b=a+MAP;
            double arm=R*cos(2*PI*j1/RIMS);
            at[j0]=arm;
            mobility[j0]=dot(a,a)+dot(b,b);
            inv_rim[j0]=mobility[j0]+im[0]+im[1]+arm*arm*(ii[0]+ii[1]);
            for(int i=0;i<M;i++){
                basis[i][j0]=a[i];
                basis[M+i][j0]=b[i];
            }
        }
    }
    for(int t=0;t<ticks;t++,u+=COL,out+=26+n*M){
        double peak=0.,rimpeak=0.,stick=0.,rim=0.,duration=0.,hand=0.,mute=0.,bursts=0.;
        for(int j=0;j<20;j++){
            double sample=0.;
            for(int k=0;k<os;k++){
                double prior[2*M];
                memcpy(prior,v,n*M*sizeof(double));
                double f=(j*os+k+.5)/(20*os),cmd[COL];
                for(int l=0;l<COL;l++)cmd[l]=mix(u[l],u[l+COL],f);
                for(int s=0;s<n;s++){
                    int base=s*M;
                    nonlinear(patch+P*s*(3*M+1),field+s,q+base,v+base,dt,scale);
                    if(cmd[8]>0.){
                        const double *phi=table+s*MAP+8*NT*M;
                        double lambda=cmd[8]*dt*p[18],inv=dot(phi,phi);
                        double vel=dot(phi,v+base),J=lambda*vel/(1.+lambda*inv);
                        mute+=J*(vel-.5*J*inv);
                        for(int l=0;l<M;l++)v[base+l]-=J*phi[l];
                    }
                    if(im[s]>0.){
                        double drive=p[9]*(cmd[3+s]-drop[s])-p[10]*speed[s];
                        double torque=p[11]*(cmd[5+s]-tilt[s])-p[12]*spin[s];
                        speed[s]+=dt*im[s]*drive;
                        spin[s]+=dt*ii[s]*torque;
                        hand-=dt*drive;
                    }
                }
                /* Inertial mallet following the normal chart of the top surface. */
                *hv+=dt*(p[13]*(cmd[2]-*h)-p[14]*(*hv))/p[15];
                if(kind!=2 && cmd[0]*R>=hole && cmd[0]<=1.){
                    double phi[M],arm=cmd[0]*R*cos(cmd[1]);
                    point(table,(cmd[0]*R-hole)/(R-hole),cmd[1],phi);
                    double pos=dot(phi,q),vel=dot(phi,v),inv=dot(phi,phi);
                    double overlap=*h-dt_tip-drop[0]-tilt[0]*arm+pos;
                    if(overlap>0.){
                        double K=p[16]*(.55+cmd[9])*sqrt(overlap);
                        double F=force(overlap,*hv-speed[0]-spin[0]*arm+vel,inv+1./p[15]+im[0]+arm*arm*ii[0],
                                       K,dt*K+p[17],dt);
                        double J=dt*F;
                        *hv-=J/p[15];
                        speed[0]+=J*im[0];spin[0]+=arm*J*ii[0];
                        for(int i=0;i<M;i++)v[i]-=J*phi[i];
                        peak=fmax(peak,F);
                        stick+=J;
                    }
                    if(cmd[7]>0.){
                        double loss=cmd[7]*dt*p[18];
                        double s=dot(phi,v),imp=loss*s/(1.+loss*inv);
                        mute+=imp*(s-.5*imp*inv);
                        for(int i=0;i<M;i++)v[i]-=imp*phi[i];
                    }
                }
                *h+=dt*(*hv);
                if(n==2){
                    double total=0.;
                    double front[RIMS]={0.},back[RIMS]={0.};
                    for(int i=0;i<M;i++){
                        for(int z=0;z<RIMS;z++){
                            front[z]+=q[i]*basis[i][z];
                            back[z]+=q[M+i]*basis[M+i][z];
                        }
                    }
                    for(int j0=0;j0<RIMS;j0++){
                        int j1=(j0*7)%RIMS;
                        const double *a=table+(NR*NT+j1*(NT/RIMS))*M;
                        const double *b=a+MAP;
                        double arm=at[j0];
                        double depth=drop[0]+drop[1]+arm*(tilt[0]+tilt[1])-gap-front[j0]-back[j0];
                        if(depth<=0.)continue;
                        double inv=inv_rim[j0];
                        double closing=speed[0]+speed[1]+arm*(spin[0]+spin[1])-dot(v,a)-dot(v+M,b);
                        double F=force(depth,closing,inv,p[19],p[20],dt);
                        double J=F*dt;
                        for(int i=0;i<M;i++){
                            v[i]+=J*a[i];
                            v[M+i]+=J*b[i];
                        }
                        for(int s=0;s<2;s++){
                            speed[s]-=J*im[s];spin[s]-=arm*J*ii[s];
                        }
                        /* Effective rim microslip and clamp losses. Local
                           relative bending is resisted only under load.
                           The support absorbs the reaction. The force
                           cannot exceed the Coulomb bound in this port. */
                        if(F>0.){
                            double urel=dot(v,a)-dot(v+M,b);
                            double mobile=mobility[j0];
                            double load=(kind==3?.23:.093)*F;
                            double z=load/.046;
                            double Jd=clamp(dt*z*urel/(1.+dt*z*mobile),-dt*load,dt*load);
                            for(int l=0;l<M;l++){v[l]-=Jd*a[l];v[l+M]+=Jd*b[l];}
                            mute+=Jd*(urel-.5*Jd*mobile);
                        }
                        total+=F;
                    }
                    if(total>0.){
                        if(!*persist)bursts++;
                        duration+=dt;
                    }
                    *persist=total>0.;
                    rim+=total*dt;
                    rimpeak=fmax(rimpeak,total);
                }
                for(int s=0;s<n;s++){
                    drop[s]+=speed[s]*dt;
                    tilt[s]+=spin[s]*dt;
                    const double *a=modes+7*M*s;
                    for(int i=0;i<M;i++){
                        int l=s*M+i;
                        double old=q[l],mom=v[l]*a[4*M+i];
                        q[l]=a[M+i]*old+a[2*M+i]*mom;
                        v[l]=a[M+i]*mom-a[3*M+i]*old;
                        sample+=(a[5*M+i]*(v[l]-prior[l])+a[6*M+i]*(q[l]-old))/dt;
                    }
                }
            }
            *audio++=sample/os;
        }
        for(int s=0;s<2;s++){
            out[14+s]=drop[s];out[16+s]=tilt[s];out[18+s]=speed[s];out[20+s]=spin[s];
            out[22+s]=out[24+s]=0.;
            if(s>=n)continue;
            const double *a=modes+7*M*s;
            for(int i=0;i<M;i++){
                int l=s*M+i;
                double w=q[l]*a[i];
                out[22+s]+=.5*(w*w+v[l]*v[l]);
            }
            out[24+s]=reference_energy(patch+P*s*(3*M+1),q+s*M,scale);
            if(!(out[22+s]<1000. && fabs(*h)<.5 && fabs(tilt[s])<2.))return t+1;
        }
        out[0]=-stick*2400.;out[1]=-rim*2400.;out[2]=peak;out[3]=rimpeak;
        out[4]=stick;out[5]=rim;out[6]=*h;out[7]=*hv;out[8]=duration;
        out[9]=hand*2400.;out[10]=mute;out[11]=bursts;
        out[12]=out[22]+out[23]+out[24]+out[25];out[13]=gap-drop[0]-drop[1];
        memcpy(out+26,q,sizeof(double)*M*n);
    }
    return 0;
}
