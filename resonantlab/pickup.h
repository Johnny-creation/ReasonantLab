/* One 6-pole pickup. A field aperture samples transverse velocities.
 * Faraday voltage = -grad(linkage).velocity. Reciprocal electromagnetic
 * force = I grad(linkage). Output is load voltage, not speaker pressure. */
typedef struct {
    double x,gap,R,L,C,load,flux_scale,current,voltage;
    struct {int i;double u,gap;} stop[3][6];
    int knot[6][3];
    double frac[6][3],phi0[6];
} Pickup;
static inline void pickup_init(Pickup*p,Wire *w,const double *cfg){
    p->x=cfg[0];p->gap=cfg[1];p->R=cfg[2];p->L=cfg[3];p->C=cfg[4];p->load=cfg[5];
    p->flux_scale=cfg[6];
    for(int j=0;j<6;j++){
        p->phi0[j]=p->flux_scale*w[j].radius*w[j].radius;
        for(int k=0;k<3;k++){
            double x=p->x+.003*(k-1);int i=0;
            while(i<w[j].n-1 && w[j].x[i+1]<x)i++;
            p->knot[j][k]=i;
            p->frac[j][k]=(x-w[j].x[i])*w[j].ih[i+1];
        }
    }
}
/* A transverse section of each 4.8 mm cylindrical pole has a flat
 * crown, rounded by the radius of the string. The active pickup is the
 * nearest adjustable bank. Two passive banks remain mechanical stops. */
static inline void pole_init(Pickup*p,Wire*w,Body*b){
    double axis[3]={.046,.092,.137};
    int live=0;
    for(int i=1;i<3;i++) if(fabs(p->x-axis[i])<fabs(p->x-axis[live]))live=i;
    axis[live]=p->x;
    for(int a=0;a<3;a++)for(int j=0;j<6;j++){
        double x=axis[a];
        int i=0;while(i<w[j].n-1 && w[j].x[i+1]<x)i++;
        p->stop[a][j].i=i;
        p->stop[a][j].u=(x-w[j].x[i])*w[j].ih[i+1];
        p->stop[a][j].gap=(live==a)?p->gap:.003;
        body_place(b,23+6*a+j,1,x,(2.5-j)*(BRIDGE_STEP-TAPER*x/L));
    }
}
static inline void pole_contact(Pickup*p,Wire*w,Body*b,double*out){
    const double K=1.35e6,C=.78;
    for(int a=0;a<3;a++)for(int j=0;j<6;j++){
        Wire*s=w+j;
        if(s->peg.broken)continue;
        int i=p->stop[a][j].i,P=23+a*6+j;
        double v=p->stop[a][j].u,u=1.-v;
        double z=u*s->d[i].z+v*s->d[i+1].z-p->stop[a][j].gap;
        if(z<-.00035)continue;
        z-=body_pos(b,P);
        double y=u*s->d[i].y+v*s->d[i+1].y;
        double vy=u*s->v[i].y+v*s->v[i+1].y;
        double vz=u*s->v[i].z+v*s->v[i+1].z-body_vel(b,P);
        double lateral=fmax(fabs(y)-.0024,0.),h=fmax(0.,s->radius-z);
        if(lateral>s->radius)continue;
        double r=hypot(lateral,h);
        double nz=lateral==0.?1.:h/r,ny=lateral==0.?0.:copysign(lateral/r,y);
        double pen=lateral==0.?z:s->radius-r;
        double vel=vz*nz-vy*ny;
        if(pen+dt*vel<=0.)continue;
        double inv=u*u*s->invm[i]+v*v*s->invm[i+1];
        for(int m=0;m<NSOLID;m++){
            double a=b->ports[P].p[m]*nz;
            inv+=a*a/b->m[m];
        }
        double force=fmax(0.,(K*(pen+dt*vel)+C*vel)/(1.+dt*(K*dt+C)*inv));
        double J=force*dt;
        s->v[i].z-=u*s->invm[i]*J*nz;s->v[i+1].z-=v*s->invm[i+1]*J*nz;
        s->v[i].y+=u*s->invm[i]*J*ny;s->v[i+1].y+=v*s->invm[i+1]*J*ny;
        for(int m=0;m<NSOLID;m++)b->v[m]+=J*nz*b->ports[P].p[m]/b->m[m];
        out[5]=fmax(out[5],force);out[6]=fmax(out[6],pen);out[7]+=J;
    }
}
static inline double pickup_advance(Pickup*p,Wire*w,Body*b,double *out){
    const double pole2=.0024*.0024;
    double emf=0.,phi=0.,grad[6][3][2]={0};
    for(int j=0;j<6;j++){
        if(w[j].peg.broken)continue;
        for(int k=0;k<3;k++){
            int i=p->knot[j][k];double h=p->frac[j][k],a=1.-h;
            double z=p->gap+w[j].radius-(a*w[j].d[i].z+h*w[j].d[i+1].z)+body_pos(b,22);
            double y=a*w[j].d[i].y+h*w[j].d[i+1].y;
            double v=a*w[j].v[i].z+h*w[j].v[i+1].z-body_vel(b,22);
            double u=a*w[j].v[i].y+h*w[j].v[i+1].y;
            double r2=z*z+y*y+pole2;
            double f=p->phi0[j]*(k==1?.5:.25)*pow(pole2/r2,1.5);
            grad[j][k][0]=-3.*f*y/r2;
            grad[j][k][1]= 3.*f*z/r2;
            emf-=grad[j][k][0]*u+grad[j][k][1]*v;
            phi+=f;
        }
    }
    /* Implicit midpoint discretization of series R,L and shunt C || load. */
    double z=2.*p->L/dt, y=2.*p->C/dt;
    double V=(z*p->current+emf+(z+p->R)*y*p->voltage)/((z+p->R)*(y+1./p->load)+1.);
    double I=V*(y+1./p->load)-y*p->voltage;
    p->current=2.*I-p->current;p->voltage=2.*V-p->voltage;
    for(int j=0;j<6;j++)for(int k=0;k<3;k++){
        int i=p->knot[j][k];double h=p->frac[j][k];
        double fy=grad[j][k][0]*I*dt,fz=grad[j][k][1]*I*dt;
        w[j].v[i].y+=fy*(1.-h)*w[j].invm[i];w[j].v[i+1].y+=fy*h*w[j].invm[i+1];
        w[j].v[i].z+=fz*(1.-h)*w[j].invm[i];w[j].v[i+1].z+=fz*h*w[j].invm[i+1];
        for(int m=0;m<NSOLID;m++)b->v[m]-=b->ports[22].p[m]*fz/b->m[m];
    }
    if(out){out[0]=phi;out[1]=emf;out[2]=I;out[3]=V;out[4]+=dt*V*V/p->load;}
    return V;
}
