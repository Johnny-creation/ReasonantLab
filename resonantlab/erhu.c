// Reuse the staggered stiff-string lines and the implicit rosin law.
// The threaded hair and membrane-air-bridge system have their own state.
#include "bowed.c"

#define ER_MODES 80
#define ER_COLS 7
#define ER_TRACE 26

typedef struct {
    State mechanics;
    double half_gap, height_ratio, string_ratio;
    double hair, velocity;
    double b[ER_MODES][9], q[ER_MODES], v[ER_MODES], volume_velocity;
    double crown, roll, head, outlet, pressure;
} Erhu;

size_t erhu_bytes(void) { return sizeof(Erhu); }

int erhu_init(Erhu *e, const double *cfg, const double *w, const double *modes) {
    memset(e,0,sizeof(*e));
    State *s=&e->mechanics;
    s->L=cfg[0];
    e->half_gap=.5*cfg[1];
    e->height_ratio=cfg[2]/cfg[3];
    e->string_ratio=e->half_gap/cfg[3];
    s->sub=(int)cfg[4];
    s->thermal=(int)cfg[5];
    s->h=1./(FS*s->sub);
    s->width=.006;
    memcpy(e->b,modes,sizeof(e->b));
    for (int j=0; j<2; ++j,w+=5) {
        String *r=&s->str[j];
        r->mu=w[0]; r->r=w[1]; r->T=r->tension=w[2]; r->EI=w[3]; r->EA=w[4];
        if (initialize_line(&r->y,s->L,s->h,r->mu,r->T,r->EI,1.05,.00135)) return 1;
        r->z=r->y;
        double vel=4.4*sqrt(r->T/r->mu), Z=3.1*sqrt(r->mu*r->T);
        r->torsion=vel*Z;
        if (initialize_line(&r->twist,s->L,s->h,Z/vel,r->torsion,0.,46.,.0014)) return 1;
    }
    return 0;
}

// The bow control is signed external effort. A compliant transverse carriage
// has to traverse the gap before either of two unilateral contacts can load.
// The same contact impulse acts back on this carriage and the string.
static void thread(Erhu *e, const Port *p, double input, int active, double *N) {
    State *s=&e->mechanics;
    const double h=s->h, m=.00068, stiffness=81., drag=.54;
    const double gain=h/(m+h*drag+h*h*stiffness);
    double v=(e->velocity*m/h+input-stiffness*e->hair)*gain;
    if (active) {
        for (int j=0; j<2; ++j) {
            String *r=&s->str[j];
            double sign=j ? 1. : -1.;
            double gap=e->half_gap-r->r-.00028;
            double d=sign*(e->hair-at(r->z.q,p[j]))-gap;
            double approach=sign*(v-at(r->z.v,p[j]));
            if (d+h*approach<=0.) continue;
            const double k=4900., C=h*k+.23;
            N[j]=fmax(0.,(k*d+C*approach)/(1.+C*(gain+compliance(&r->z,p[j]))));
            push(&r->z,p[j],sign*N[j]);
            v-=gain*sign*N[j];
        }
    }
    e->velocity=v;
    e->hair+=h*v;
}

// Fingering both strings without a fingerboard. A stationary fingertip
// opposes local velocity in both polarizations, with finite traction.
static void stop_string(String *r, double x, double load) {
    if (load<=0. || x<=0.) return;
    Port p=port(&r->y,x,.004);
    double R=.5*compliance(&r->y,p)+.00045/load;
    double y=-mid(&r->y,p)/R, z=-mid(&r->z,p)/R;
    double gain=.86*load/fmax(.86*load,sqrt(y*y+z*z));
    push(&r->y,p,gain*y); push(&r->z,p,gain*z);
}

static double membrane(Erhu *e, double normal, double moment, double mute) {
    const double h=e->mechanics.h;
    double Y=0., free=0.;
    for (int i=0; i<ER_MODES; ++i) {
        const double *b=e->b[i];
        double v=e->v[i];
        e->v[i]+=h*(normal*b[2]+moment*b[3]-sq(b[0])*e->q[i]-2.*b[1]*v);
        free+=.5*(v+e->v[i])*b[2];
        Y+=.5*h*sq(b[2]);
    }
    double brake=9.*mute*free/(1.+9.*mute*Y);
    double U=0.;
    e->crown=e->roll=e->head=e->outlet=e->pressure=0.;
    for (int i=0; i<ER_MODES; ++i) {
        const double *b=e->b[i];
        e->v[i]-=h*brake*b[2];
        e->q[i]+=h*e->v[i];
        e->crown+=b[2]*e->q[i]; e->roll+=b[3]*e->q[i];
        e->head+=b[6]*e->q[i]; e->outlet+=b[7]*e->q[i];
        e->pressure+=b[8]*e->q[i];
        // Effective observation at the membrane side, with a rear aperture.
        U+=(b[4]-.62*b[5])*e->v[i];
    }
    double p=1.204/(4.*PI)*(U-e->volume_velocity)/h;
    e->volume_velocity=U;
    return p;
}

int erhu_run(Erhu *e, int n, const double *ctrl, double *audio, double *out) {
    State *s=&e->mechanics;
    double h=s->h, dt=1./(20*s->sub);
    for (int tick=0; tick<n; ++tick,ctrl+=ER_COLS,out+=ER_TRACE) {
        for (int frame=0; frame<20; ++frame) {
            double pcm=0.;
            for (int step=0; step<s->sub; ++step) {
                double a[ER_COLS], t=dt*(frame*s->sub+step+.5);
                for (int k=0;k<ER_COLS;++k)
                    a[k]=ctrl[k]+t*(ctrl[ER_COLS+k]-ctrl[k]);
                Port p[2]; double N[2]={0.,0.}, force=0., torque=0.;
                for (int j=0; j<2; ++j) {
                    String *r=&s->str[j];
                    r->tension=r->T+extension(r)*r->EA/s->L;
                    if (!(r->tension<1.35*r->T)) return tick+1;
                    double fy=kick(&r->y,r->tension), fz=kick(&r->z,r->tension);
                    kick(&r->twist,r->torsion);
                    force+=fy;
                    torque+=(j ? 1. : -1.)*e->string_ratio*fy-e->height_ratio*fz;
                    if (j==0 && a[5]) push(&r->y,port(&r->y,.24*s->L,.005),a[5]);
                    stop_string(r,s->L-a[3],a[3]>0. ? a[4] : 0.);
                    p[j]=port(&r->y,a[2],s->width);
                }
                thread(e,p,a[1],a[2]>=.055,N);
                for (int j=0; j<2; ++j) {
                    String *r=&s->str[j];
                    Port twist=port(&r->twist,a[2],s->width);
                    double stick=0., diss=0.;
                    double F=rosin(r,s,p[j],twist,N[j],a[0],&stick,&diss);
                    out[0]-=dt*F; out[1]+=dt*(j ? -1. : 1.)*N[j];
                    out[4+j]+=dt*N[j]; out[6+j]+=dt*F; out[8+j]+=dt*stick;
                    out[25]+=diss;
                    drift(&r->y,h); drift(&r->z,h); drift(&r->twist,h);
                }
                out[12]+=force*dt;
                out[13]+=torque*dt;
                pcm+=membrane(e,force,torque,a[6]);
                for (int j=0; j<2; ++j) {
                    String *r=&s->str[j];
                    double u=e->crown+(j ? 1. : -1.)*e->string_ratio*e->roll;
                    double w=-e->height_ratio*e->roll;
                    r->y.v[0]=(u-r->y.q[0])/h;
                    r->z.v[0]=(w-r->z.q[0])/h;
                    r->y.q[0]=u; r->z.q[0]=w;
                }
            }
            *audio++=pcm/s->sub;
        }
        out[14]=e->crown; out[15]=e->roll; out[16]=e->head; out[17]=e->outlet;
        out[18]=e->pressure; out[19]=e->hair;
        for (int j=0; j<2; ++j) {
            String *r=&s->str[j];
            out[2+j]=r->y.q[(int)(.39*r->y.n)];
            out[10+j]=r->heat; out[20+j]=r->tension;
            out[22+j]=mechanical(&r->y,h,r->T)+mechanical(&r->z,h,r->T)
                     +mechanical(&r->twist,h,r->torsion)+.5*r->EA/s->L*sq(extension(r));
        }
        for (int i=0; i<ER_MODES; ++i)
            out[24]+=.5*(sq(e->v[i])+sq(e->b[i][0])*e->q[i]*(e->q[i]-h*e->v[i]));
    }
    return 0;
}
