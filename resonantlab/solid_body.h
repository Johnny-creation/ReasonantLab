/* Low-order transverse solid-body compliance. Mode shapes approximate the
 * neck / alder slab with a supported rectangular Ritz expansion. */
#define NSOLID 12
typedef struct {
  double v[NSOLID],q[NSOLID],k[NSOLID],m[NSOLID],keep[NSOLID],dt;
  struct {int count;double p[NSOLID];} ports[41];
} Body;
static inline void body_place(Body *b,int port,int surface,double x,double y){
    b->ports[port].count=0;
    if(surface>2 || x<-.134 || x>.265 || fabs(y)>.162)return;
    b->ports[port].count=NSOLID;
    for(int i=0;i<NSOLID;i++){
        double a=(i%4)*3.141592653589793/.399;
        double h=(i/4)*3.141592653589793/.324;
        b->ports[port].p[i]=cos(a*(x+.134))*cos(h*(y+.162))*(surface==2?-1.:1.);
    }
}
static inline void body_init(Body*b,double dt){
    memset(b,0,sizeof(*b));b->dt=dt;
    const double rho=475.,thick=.044,E=9.8e9,nu=.30;
    double rigidity=E*pow(thick,3)/(12.*(1.-nu*nu));
    for(int i=0;i<NSOLID;i++){
        double a=(i%4)*3.141592653589793/.399;
        double h=(i/4)*3.141592653589793/.324;
        b->m[i]=rho*.399*.324*.78*thick/((a>0?2.:1.)*(h>0?2.:1.));
        b->k[i]=235000.+b->m[i]*rigidity/(rho*thick)*pow(a*a+.42*h*h,2);
        b->keep[i]=exp(-.054*dt*sqrt(b->k[i]/b->m[i]));
    }
    for(int j=0;j<6;j++)body_place(b,j,1,0.,(2.5-j)*.0105);
}
static inline double body_pos(Body*b,int j){
    double u=0.;for(int k=0;k<b->ports[j].count;k++)u+=b->q[k]*b->ports[j].p[k];return u;
}
static inline double body_vel(Body*b,int j){
    double u=0.;for(int k=0;k<b->ports[j].count;k++)u+=b->v[k]*b->ports[j].p[k];return u;
}
static inline void body_step(Body*b,double *f){
    for(int k=0;k<NSOLID;k++){
        double force=-b->k[k]*b->q[k];
        for(int j=0;j<22;j++)if(f[j]&&b->ports[j].count)force+=b->ports[j].p[k]*f[j];
        b->v[k]=b->keep[k]*(b->v[k]+b->dt*force/b->m[k]);
        b->q[k]+=b->dt*b->v[k];
    }
}
static inline double body_energy(Body*b){
    double e=0.;for(int k=0;k<NSOLID;k++)e+=.5*(b->k[k]*b->q[k]*b->q[k]+b->m[k]*b->v[k]*b->v[k]);
    return e;
}
