/* Three translation coordinates of a tool in a moving compliance frame.
 * p, v are absolute tip coordinates in SI. The command is the stress-free
 * tip trajectory from the holder, not the actual trajectory. */
typedef struct {
    int enabled, initialized;
    double m,length, K[3], C[3], p[3], v[3];
} Pick;
static inline void project_axes(double *a, double c, double s) {
    double y=a[1], z=a[2];
    a[1]=c*y+s*z;
    a[2]=-s*y+c*z;
}
static inline void pick_step(Pick *p, const double *a, const double *b,
                             double fraction, const double *angle, const double *contact, double *out) {
    double w=angle[0]+fraction*(angle[1]-angle[0]);
    double omega=(angle[1]-angle[0])*RATE, c=cos(w),s=sin(w);
    double d[3],dv[3],load[3],loss=0.,stored=0.;
    for(int i=0;i<3;i++){
        double u=(a[i]+fraction*(b[i]-a[i]))*.001;
        d[i]=u-p->p[i];
        dv[i]=(b[i]-a[i])*2.4-p->v[i];
    }
    project_axes(d,c,s);
    project_axes(dv,c,s);
    /* Derivatives in the rotating basis include holder rotation. */
    dv[1]+=omega*d[2];dv[2]-=omega*d[1];
    /* Inextensible Euler-Bernoulli cantilever, tip-load shape:
       1/2 integral (dy/dx)^2 dx = 3 dy_tip^2 / (5 L).
       The tip rises as the blade bends. Apply the transpose of the
       constraint Jacobian to the spring and dashpot loads. */
    double depth=d[2],slope=1.2*d[1]/p->length;
    d[2]+=.5*slope*d[1];
    dv[2]+=slope*dv[1];
    for(int i=0;i<3;i++){
        load[i]=p->K[i]*d[i]+p->C[i]*dv[i];
        loss+=p->C[i]*dv[i]*dv[i];
        stored+=.5*(p->m*p->v[i]*p->v[i]+p->K[i]*d[i]*d[i]);
    }
    load[1]+=slope*load[2];
    d[2]=depth;
    /* Generalized torque returned at the clamp for the roll coordinate. */
    out[9]+=(load[2]*d[1]-load[1]*d[2])/SUB;
    project_axes(load,c,-s);
    for(int i=0;i<3;i++){
        p->v[i]+=dt*(contact[i]+load[i])/p->m;
        p->p[i]+=dt*p->v[i];
        out[i]=p->p[i];
        out[i+3]=p->v[i];
        out[i+6]-=load[i]/SUB;
    }
    out[10]=stored;
    out[11]+=loss*dt;
}
