/* Reversible modal drift, dissipative kicks, and a compliant driven point.
   All modal vectors are mass normalized. SI. No scheduler or pitch input. */
#include <math.h>
#include <string.h>

int chime_run(int ticks,const double *u,const double *p,const double *rack,
              const double *phi,const double *mat,double *state,double *a,double *log){
    const int kind=p[0],items=p[1],ny=p[2],nx=p[3],m=p[4],n=p[5],os=p[6];
    if(kind<0||kind>2||items<1||items>24||m<1||m>64||n>320||
       n!=(kind==2?m:items*m)||os<1||os>8||ny<2||nx<1)return -1;
    const double dt=1./(48000.*os),gap=p[7],mass=p[8],spring=p[9],drag=p[10],
                 contact=p[11],loss=p[12],r=p[13],mute=p[14],zeta=loss+dt*contact;
    double *q=state,*v=q+n,*h=v+n,*hv=h+1;
    const double *om=mat,*c=mat+n,*s=c+n,*t=s+n,*d=t+n,*re=d+n,*im=re+n;
    for(int i=0;i<ticks;i++,u+=4,log+=2*n+10){
        double impulse=0.,peak=0.,touch=0.,driver=0.,dampLoss=0.,compression=0.;
        for(int j=0;j<20;j++){
            double pressure=0.;
            for(int k=0;k<os;k++){
                const double time=(j*os+k+.5)/(20.*os);
                double cmd[4];
                for(int l=0;l<4;l++)cmd[l]=u[l]+time*(u[l+4]-u[l]);
                /* Position follows the rack's unrolled face coordinate.
                   A gap in the physical rack has no contact basis. */
                int idx=-1;
                double x=0.,offset=0.,y=cmd[1];
                for(int ii=0;ii<items;ii++){
                    const double *obj=rack+3*ii;
                    const double dx=cmd[0]-obj[0],b=obj[1];
                    if(fabs(dx)>(kind==1?b*2./3.:b+(kind==2?r:0.)))continue;
                    idx=ii;
                    if(kind==2){
                        /* A round tip rolls over the free edge or side. */
                        double dy=fmax(0.,y-1.)*obj[2],ex=fmax(0.,fabs(dx)-b);
                        double r2=r*r-dy*dy-ex*ex;
                        if(r2<=0.)idx=-1;
                        else offset=r-sqrt(r2);
                    }else if(kind==0){
                        const double radius=b+r;
                        offset=radius-sqrt(radius*radius-dx*dx);
                    }else x=.5*(1.+dx/b)*(nx-1);
                    break;
                }
                const double drive=spring*(cmd[2]-*h)-drag*(*hv);
                *hv+=dt*drive/mass;
                driver+=drive*dt;
                if(idx>=0){
                    x=fmin(nx-1.,fmax(0.,x));
                    y=(ny-1)*fmin(1.,y);
                    int l=(int)x,b=(int)y;
                    double fy=y-b,fx=x-l;
                    const double *a0=phi+((idx*ny+b)*nx+l)*m;
                    const double *a1=a0+(l+1<nx?m:0);
                    int step=b+1<ny?nx*m:0;
                    double B[64],pos=0.,speed=0.,inv=0.;
                    int base=kind==2?0:idx*m;
                    for(int g=0;g<m;g++){
                        B[g]=(1.-fy)*((1.-fx)*a0[g]+fx*a1[g])+
                            fy*((1.-fx)*a0[g+step]+fx*a1[g+step]);
                        pos+=B[g]*q[base+g];
                        speed+=B[g]*v[base+g];
                        inv+=B[g]*B[g];
                    }
                    /* A passive local velocity shunt (felt pad). */
                    if(cmd[3]>0.){
                        double J=dt*cmd[3]*mute*speed/(1.+dt*cmd[3]*mute*inv);
                        for(int g=0;g<m;g++)v[base+g]-=B[g]*J;
                        dampLoss+=J*(speed-.5*inv*J);
                        speed-=inv*J;
                    }
                    /* Backward velocity solve for the normal force. Exactly
                       the opposite impulse is returned to the mobile tool. */
                    double depth=*h-gap-offset-pos;
                    if(depth>0.){
                        double f=fmax(0.,(contact*depth+zeta*(*hv-speed))/
                                            (1.+zeta*dt*(1./mass+inv)));
                        double J=dt*f;
                        *hv-=J/mass;
                        for(int g=0;g<m;g++)v[base+g]+=B[g]*J;
                        peak=fmax(peak,f);
                        compression=fmax(compression,depth);
                        impulse+=J;
                        if(f>0.)touch+=dt;
                    }
                }
                *h+=dt*(*hv);
                double sample=0.;
                for(int g=0;g<n;g++){
                    double w=v[g]*d[g],old=q[g];
                    q[g]=c[g]*old+s[g]*w;
                    v[g]=c[g]*w-t[g]*old;
                    /* Narrow-band retarded surface pressure quadrature. */
                    sample+=re[g]*q[g]+im[g]*v[g];
                }
                pressure+=sample;
            }
            *a++=pressure/os;
        }
        double energy=0.;
        for(int g=0;g<n;g++){
            double z=q[g]*om[g];
            energy+=.5*(z*z+v[g]*v[g]);
        }
        if(!(energy>=0. && energy<1000. && fabs(*h)<.5))return i+1;
        log[0]=-impulse*2400.; log[1]=impulse; log[2]=peak; log[3]=*h;
        log[4]=*hv; log[5]=driver*2400.;log[6]=touch;log[7]=energy;
        log[8]=dampLoss;log[9]=compression;
        memcpy(log+10,q,2*n*sizeof(double));
    }
    return 0;
}
