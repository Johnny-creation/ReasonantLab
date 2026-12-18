/* Two compliant tools sharing the chimes.c modal bank and the same clock.
   Each hand supplies rack coordinate, span, unloaded drop and additional
   clearance of the local surface below the work plane. Both tips see the
   same modal displacement and exchange momentum with the same bodies.
   All modal vectors are mass normalized. SI. No scheduler or pitch input. */
#include <math.h>
#include <string.h>

int step(int ticks,const double *u,const double *p,const double *rack,
              const double *phi,const double *mat,double *state,double *a,double *log){
    const int kind=p[0],items=p[1],ny=p[2],nx=p[3],m=p[4],n=p[5],os=p[6];
    if(kind<0||kind>2||items<1||items>24||m<1||m>64||n>320||
       n!=(kind==2?m:items*m)||os<1||os>8||ny<2||nx<1)return -1;
    const double dt=1./(48000.*os),gap=p[7],mass=p[8],spring=p[9],drag=p[10],
                 contact=p[11],loss=p[12],r=p[13],zeta=loss+dt*contact;
    double *q=state,*v=q+n,*tips=v+n;
    const double *om=mat,*c=mat+n,*s=c+n,*t=s+n,*d=t+n,*re=d+n,*im=re+n;
    for(int i=0;i<ticks;i++,u+=8,log+=2*n+12){
        double impulse[2]={0},peak[2]={0},index[2]={-1,-1};
        for(int j=0;j<20;j++){
            double pressure=0.;
            for(int k=0;k<os;k++){
                const double time=(j*os+k+.5)/(20.*os);
                /* Solve both unilateral contacts at the same time. A shared box
                   or two tips on the same bell have nonzero cross mobility. */
                double basis[2][64], rhs[2]={0}, diagonal[2]={1,1};
                int start[2]={-1,-1}, body[2]={-1,-1};
                for(int hand=0;hand<2;++hand){
                    const double *in=u+4*hand;
                    double *h=tips+2*hand,*hv=h+1;
                    double cmd[4];
                    for(int l=0;l<4;l++)cmd[l]=in[l]+time*(in[l+8]-in[l]);
                    /* Position follows the rack's unrolled face coordinate.
                       A gap in the physical rack has no contact basis. */
                    int idx=-1;
                    double x=0.,offset=cmd[3],y=cmd[1];
                    for(int ii=0;ii<items && y>=0. && (kind==2||y<=1.);ii++){
                        const double *obj=rack+3*ii;
                        const double dx=cmd[0]-obj[0],b=obj[1];
                        if(fabs(dx)>(kind==1?b*2./3.:b+(kind==2?r:0.)))continue;
                        idx=ii;
                        if(kind==2){
                            /* A round tip rolls over the free edge or side. */
                            double dy=fmax(0.,y-1.)*obj[2],ex=fmax(0.,fabs(dx)-b);
                            double r2=r*r-dy*dy-ex*ex;
                            if(r2<=0.)idx=-1;
                            else offset+=r-sqrt(r2);
                        }else if(kind==0){
                            const double radius=b+r;
                            offset+=radius-sqrt(radius*radius-dx*dx);
                        }else x=.5*(1.+dx/b)*(nx-1);
                        break;
                    }
                    const double drive=spring*(cmd[2]-*h)-drag*(*hv);
                    *hv+=dt*drive/mass;

                    if(idx>=0){
                        x=fmin(nx-1.,fmax(0.,x));
                        y=(ny-1)*fmin(1.,y);
                        int l=(int)x,b=(int)y;
                        double fy=y-b,fx=x-l;
                        const double *a0=phi+((idx*ny+b)*nx+l)*m;
                        const double *a1=a0+(l+1<nx?m:0);
                        int step=b+1<ny?nx*m:0;
                        double *B=basis[hand],pos=0.,speed=0.,inv=0.;
                        int base=kind==2?0:idx*m;
                        for(int g=0;g<m;g++){
                            B[g]=(1.-fy)*((1.-fx)*a0[g]+fx*a1[g])+
                                fy*((1.-fx)*a0[g+step]+fx*a1[g+step]);
                            pos+=B[g]*q[base+g];
                            speed+=B[g]*v[base+g];
                            inv+=B[g]*B[g];
                        }
                        double depth=*h-gap-offset-pos;
                        if(depth>0.){
                            start[hand]=base;
                            body[hand]=idx;
                            rhs[hand]=contact*depth+zeta*(*hv-speed);
                            diagonal[hand]=1.+zeta*dt*(1./mass+inv);
                        }
                    }
                }
                double cross=0.;
                if(start[0]>=0 && start[0]==start[1]){
                    for(int g=0;g<m;g++)cross+=basis[0][g]*basis[1][g];
                    cross*=dt*zeta;
                }
                /* Positive-definite two-contact active set. A separating tip
                   can receive no tensile impulse, even on a sounding tine. */
                double f[2];
                const double a0=diagonal[0],a1=diagonal[1],c0=rhs[0],c1=rhs[1];
                if(cross==0.){
                    f[0]=fmax(0.,c0/a0);
                    f[1]=fmax(0.,c1/a1);
                }else if(c0<=0. && c1<=0.){
                    f[0]=f[1]=0.;
                }else if(c0>0. && c1*a0<=c0*cross){
                    f[0]=c0/a0; f[1]=0.;
                }else if(c1>0. && c0*a1<=c1*cross){
                    f[1]=c1/a1; f[0]=0.;
                }else{
                    double det=a0*a1-cross*cross;
                    f[0]=(a1*c0-cross*c1)/det;
                    f[1]=(a0*c1-cross*c0)/det;
                }
                for(int hand=0;hand<2;hand++){
                    double *h=tips+2*hand,*hv=h+1;
                    if(f[hand]>0.){
                        double J=dt*f[hand];
                        *hv-=J/mass;
                        for(int g=0;g<m;g++)v[start[hand]+g]+=basis[hand][g]*J;
                        if(f[hand]>peak[hand]){
                            peak[hand]=f[hand];
                            index[hand]=body[hand];
                        }
                        impulse[hand]+=J;
                    }
                    *h+=dt*(*hv);
                }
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
        if(!(energy>=0. && energy<1000. && fabs(tips[0])<.5 && fabs(tips[2])<.5))
            return i+1;
        for(int l=0;l<2;l++){
            log[l]=-impulse[l]*2400.;
            log[2+l]=peak[l];
            log[4+l]=tips[2*l];
            log[6+l]=tips[2*l+1];
            log[8+l]=index[l];
            log[10+l]=impulse[l];
        }
        memcpy(log+12,q,2*n*sizeof(double));
    }
    return 0;
}
