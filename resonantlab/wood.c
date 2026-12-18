/* Local wood/tool contact, compliant sound box, slit or port, optional snare.
   Structural displacements positive into the cavity, driver toward its stop.
   q,v staggered, viscous losses centred, port inertance in flux coordinates. */
#include <math.h>
#include <string.h>
#define MAX 180
#define WIRES 4
#define TAPS 3
#define NW 8
typedef struct {
 double q[MAX],v[MAX],z,dz,vent,flux,compression,line[WIRES][NW],speed[WIRES][NW],lag[3];
} State;
size_t wood_size(void){return sizeof(State);}
static double hit(double x,double v,double k,double c){
 if(x<=0.)return 0.;
 return fmax(0.,x*k+v*c*fmin(1.,x*17000.));
}
int wood_run(State *s,int kind,int n,int N,int sub,const double *param,const double *modes,
 const double *map,const double *wire,const double *taps,const double *ctrl,const double *shape,
 double *y,double *out,double *hist,double *string){
 if(N<1||N>MAX)return 2;
 const double dt=1./(48000*sub),mass=param[0],gap=param[1],K=param[2],A=param[3],
   neck=param[4],res=param[5],piston=param[6],dk=param[7],dd=param[8],dr=param[9],
   inverse=kind==1?-1.:1.;
 const double *m=modes,*k=m+N,*b=k+N,*area=b+N,*rad=area+N;
 double F[MAX],transfer[MAX],u[5];
 for(int j=0;j<n;j++,out+=12,ctrl+=5,shape+=N){
  for(int l=0;l<20;l++){
   double sample=0;
   for(int r=0;r<sub;r++){
    double t=(l*sub+r+.5)/(20*sub);
    for(int h=0;h<5;h++)u[h]=ctrl[h]+t*(ctrl[h+5]-ctrl[h]);
    double x=0,v=0,vol=piston*s->z-s->vent;
    for(int i=0;i<N;i++){
     transfer[i]=shape[i]+t*(shape[N+i]-shape[i]);
     x+=s->q[i]*transfer[i];v+=s->v[i]*transfer[i];vol+=area[i]*s->q[i];
    }
    double p=K*vol;
    double f=hit(s->z-gap-inverse*x,s->dz-inverse*v,dr*u[3],param[10]*sqrt(u[3]));
    double drive=dk*(u[0]*.001-s->z);
    double acc=(drive-dd*(kind==1?u[4]:1.)*s->dz-f-piston*p)/(mass+.5*dt*dd*(kind==1?u[4]:1.));
    s->dz+=dt*acc;
    s->z+=dt*s->dz;
    for(int i=0;i<N;i++)F[i]=inverse*transfer[i]*f-area[i]*p;
    double snare=0.;
    if(kind==2){
     for(int a=0;a<WIRES;a++){
      double fw[NW]={0};
      for(int h=0;h<TAPS;h++){
       double d=-u[4]*.001,rel=0.;
       const double* row=map+(a*TAPS+h)*N;
       for(int i=0;i<N;i++){d+=s->q[i]*row[i];rel+=s->v[i]*row[i];}
       for(int e=0;e<NW;e++){double g=taps[NW*h+e];d-=s->line[a][e]*g;rel-=s->speed[a][e]*g;}
       if(d<=0)continue;
       double contact=hit(d,rel,1.25e4,.29);
       snare+=contact;
       for(int i=0;i<N;i++)F[i]-=row[i]*contact;
       for(int e=0;e<NW;e++)fw[e]+=taps[NW*h+e]*contact;
      }
      for(int e=0;e<NW;e++){
       double *q=&s->line[a][e],*v0=&s->speed[a][e];
       *v0+=dt*(fw[e]-wire[NW+e]*(*q)-wire[NW*2+e]*(*v0))/(wire[e]+dt*.5*wire[NW*2+e]);
       *q+=dt*(*v0);
      }
     }
    }
    double radiate=0,ke=0;
    for(int i=0;i<N;i++){
     double ai=(F[i]-k[i]*s->q[i]-b[i]*s->v[i])/(m[i]+dt*.5*b[i]);
     s->v[i]+=dt*ai;s->q[i]+=dt*s->v[i];
     radiate-=rad[i]*ai;
     ke+=m[i]*s->v[i]*s->v[i]+k[i]*s->q[i]*s->q[i];
    }
    /* Pressure drives a slug. In the moving jaw, the slit narrows on closure. */
    double opening=kind==1?fmax(.000009,A+.089*fmax(0.,gap-s->z)):
                           (kind==0?A*u[4]:A);
    double L=1.204*neck/fmax(opening,1e-10);
    double loss=res+1.204*.54*fabs(s->flux)/fmax(1e-14,opening*opening);
    double delta=(p-loss*s->flux)/(L+dt*loss);
    s->flux+=dt*delta;
    s->vent+=dt*s->flux;
    radiate+=delta-piston*acc*(kind==1?.16:1.);
    double mic=.09581*radiate;
    for(int i=0;i<3;i++){s->lag[i]+=(1-exp(-dt*113097.3355))*(mic-s->lag[i]);mic=s->lag[i];}
    sample+=mic;
    if(!isfinite(ke)||ke>20||fabs(p)>100000||!isfinite(mic)||fabs(s->z)>.1)return 1;
    out[0]=fmax(f,out[0]);out[1]=v;out[2]=s->z;out[3]=s->dz;
    out[4]+=dt*f;out[5]=p;out[6]=s->flux;out[7]=.5*ke;out[8]=fmax(out[8],snare);
    out[9]+=dt*snare;out[10]=opening;out[11]=drive-dd*(kind==1?u[4]:1.)*s->dz;
   }
   *y++=sample/sub;
  }
  memcpy(hist+j*N,s->q,N*sizeof(double));
  if(kind==2)memcpy(string+j*NW*WIRES,s->line,sizeof(s->line));
 }
 return 0;
}
