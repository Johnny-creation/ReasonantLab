/* Relative tissue coordinates on a 3 x 5 per-contact mass lattice.
   Each reference point follows a prescribed deep support. Only strain
   coordinates store inertia (uniform support acceleration cancelled).
   Skin/tissue restoring tractions act continuously, even after detachment. */
typedef struct {
    double height[6][20];
    double q[15][3],v[15][3],free_v[15][3],fret[20],*trace;
    double mass,kxy,kz,drag,link,floor_mu,shear[15][2],*floor_trace;
} Skin;
static inline void skin_step(Skin*s,Tip*tips,int count,const double*a,int step){
    double inv=1./s->mass;
    /* Removing the entire pad deletes its strain state. A raised pad
       retains positive radii, so it can relax without any string load. */
    if(!(a[9+3]>0.)){
        memset(s->shear,0,sizeof(s->shear));memset(s->q,0,sizeof(s->q));memset(s->v,0,sizeof(s->v));
        memset(s->free_v,0,sizeof(s->free_v));
        return;
    }
    for(int m=0;m<count;m++){
        Tip*t=&tips[m];
        if(t->id==0)continue;
        int i=t->id-1;
        const double *c=a+9*t->id;
        const int near[4]={i%5?i-1:-1,i%5<4?i+1:-1,i>=5?i-5:-1,i<10?i+5:-1};
        double xyz[3],speed[3];
        for(int d=0;d<3;d++){
            double q=s->q[i][d],v=s->v[i][d];
            double k=(d==2?s->kz:s->kxy);
            double restoring=-k*q-s->drag*v;
            for(int j=0;j<4;j++){
                int f=near[j];if(f<0)continue;
                restoring+=s->link*(s->q[f][d]-q)+.18*s->drag*(s->v[f][d]-v);
            }
            double drift=c[CTRL+3]>0?(c[CTRL+d]-c[d])*2.4:0.;
            xyz[d]=c[d]*.001+step*dt*drift+q;
            s->free_v[i][d]=v+dt*inv*restoring;
            speed[d]=drift+s->free_v[i][d];
        }
        double floorN=0;
        /* Stationary fingerboard and local rounded fret crowns. These
           support the skin and do not directly drive the acoustic output. */
        if(xyz[0]>.202 && xyz[0]<L && fabs(xyz[1])<.031 && xyz[2]<t->rad+.007){
            double top=.0039375,dx=0.,dy=0.;
            for(int j=0;j<20;j++){
                double x=xyz[0]-s->fret[j];
                if(fabs(x)>.0045)continue;
                /* The crown interpolates the same six measured offsets as
                   the string stops. Constant extensions beyond both edges. */
                double pitch=BRIDGE_STEP-TAPER*s->fret[j]/L;
                double which=2.5-xyz[1]/pitch;
                int left=(which<=0.?0:which>=5.?4:(int)which);
                double fraction=fmin(1.,fmax(0.,which-left));
                double dh=s->height[left+1][j]-s->height[left][j];
                double rise=s->height[left][j]+dh*fraction;
                double z=.00494+rise-.5*x*x/(t->rad+.001);
                if(z>top){top=z;dx=x/(t->rad+.001);dy=(which>0.&&which<5.)?dh/pitch:0.;}
            }
            double penetration=top+t->rad-xyz[2];
            if(penetration>0.){
                floorN=fmax(0.,4860.*penetration-.49*(speed[2]+dx*speed[0]+dy*speed[1]));
                double dv=inv*dt*floorN;
                speed[2]+=dv;s->free_v[i][2]+=dv;
                speed[0]+=dx*dv;s->free_v[i][0]+=dx*dv;
                speed[1]+=dy*dv;s->free_v[i][1]+=dy*dv;
#include "skin_floor.h"
            }
        }
        if(floorN<=0.){s->shear[i][0]=s->shear[i][1]=0.;}
        t->x=xyz[0];t->y=xyz[1];t->z=xyz[2];
        t->vx=speed[0];t->vy=speed[1];t->vz=speed[2];
        t->inverse_mass=inv;
        if(s->trace)s->trace[6*i+3]+=floorN/SUB;
    }
}
static inline int skin_post(Skin*s,const double*forces,int step){
    for(int i=0;i<15;i++){
        double en=0.;
        for(int d=0;d<3;d++){
            double v=s->free_v[i][d]+dt/s->mass*forces[3*(i+1)+d];
            s->v[i][d]=v;
            double q=(s->q[i][d]+=dt*v);
            if(!(fabs(q)<.012))return 1;
            if(s->trace){
                s->trace[6*i+d]=q;
                en+=.5*(s->mass*v*v+(d==2?s->kz:s->kxy)*q*q);
                s->trace[6*i+4]+=dt*s->drag*v*v;
            }
        }
        if(s->trace)s->trace[6*i+5]=en;
    }
    if(step==SUB-1 && s->trace)s->trace+=15*6;
    if(step==SUB-1 && s->floor_trace)s->floor_trace+=15*3;
    return 0;
}
