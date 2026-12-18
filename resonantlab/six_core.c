/* ZOH exact damped modal advance. State belongs to the caller. SI units. */
#include <math.h>
/* c = [A00,A01,A10,A11,B0,B1,pick,radiation] in column blocks.
   sample output: d(volume velocity)/dt. No oscillator pitch input or wave table. */
void advance(int n,int count,double *restrict state,const double *restrict c,
             double *restrict meta, double z,double v,int enabled,
             const double *restrict pl, double *restrict out) {
    double *q=state,*u=q+n;
    const double *a=c,*b=a+n,*d=b+n,*e=d+n,*g=e+n,*h=g+n,*p=h+n,*rad=p+n;
    const double fs=48000., kp=pl[0], edge=pl[1], damping=pl[2], fall=pl[3];
    double y=meta[0], w=meta[1], slip=meta[2], sum=0., peak=0., force=0.;
    for (int j=0;j<count;j++){
        double tip=z+(j+0.5)*v/fs;
        /* Positive normal compression, no attraction. A finite travel of
           the virtual blade clears the edge. Unload over the edge bevel. */
        double penetration=tip-y;
        double f=0.;
        if(enabled && penetration>0. && slip<1.){
            if(tip>=edge && slip==0.) slip=1.0/fall;
            f=kp*penetration*fmax(0., fmin(2.,1.+damping*(v-w)))*(1.-slip);
        }
        if(slip>0.)slip=fmin(1.,slip+1./fall);
        double disp=0.,vel=0.,sound=0.;
        for(int i=0;i<n;i++){
            const double x=q[i],r=u[i];
            const double nx=a[i]*x+b[i]*r+g[i]*f;
            const double nr=d[i]*x+e[i]*r+h[i]*f;
            q[i]=nx; u[i]=nr;
            disp+=p[i]*nx; vel+=p[i]*nr; sound+=rad[i]*(nr-r);
        }
        w=vel; y=disp; sum+=f; force=f; peak=fmax(peak,f);
        out[j*3]=sound*fs; out[j*3+1]=f; out[j*3+2]=disp;
    }
    meta[0]=y;meta[1]=w;meta[2]=slip;meta[3]=sum/count;meta[4]=force;meta[5]=peak;
}
