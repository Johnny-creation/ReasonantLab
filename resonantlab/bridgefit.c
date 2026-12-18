/* Calibration extension for the nylon build. Reuse the same structs and the
 * same time integrator. Positive physical scalings are applied once at rest.
 * No measured signal is retained by the runtime. */
#define RL_NYLON
#include "continuum.c"

enum {BF_P=10, BF_R=1+SB_JOINTS, BF_COL=3+BF_R+3};
static double drag_coefficient(const Body *b,int i) {
    return (1.-b->retain[i])/b->impulse[i];
}

static void apply_body(Body *b,const double *p) {
    int change=0;
    for(int j=0;j<BF_P;j++) change |= p[j]!=1.;
    if(!change) return;
    for(int n=0;n<SB_N;n++) {
        double m=b->mass[n], k=b->stiff[n], c=drag_coefficient(b,n);
        if(n<SB_TOP) {
            /* The three elementary contributions of the existing mapped
             * orthotropic plate are independently identifiable only up to
             * the chosen smoothness priors. Preserve their positivity. */
            const double x=(n/10+1)/.450, y=(n%10+1)/.315;
            double xx=78.*x*x*x*x, xy=47.*x*x*y*y, yy=31.*y*y*y*y;
            m*=p[0];
            k*=(p[1]*xx+p[2]*xy+p[3]*yy)/(xx+xy+yy);
            c*=p[4];
        } else if(n<SB_TOP+SB_BACK) {
            k*=p[5];
            c*=p[6];
        } else if(n==SB_AIR) {
            m*=p[8];
        }
        // Preserve the exact no-op path, including staggered damping factors.
        // A tiny round trip here can change a much later stick-slip event.
        if(m==b->mass[n] && k==b->stiff[n] && c==drag_coefficient(b,n)) continue;
        b->mass[n]=m;
        b->stiff[n]=k;
        double den=m+.5*b->dt*c;
        b->retain[n]=(m-.5*b->dt*c)/den;
        b->impulse[n]=b->dt/den;
    }
    b->bulk*=p[7];
    for(int i=0;i<SB_JOINTS;i++)
        for(int j=0;j<SB_LEGS;j++) b->joints[i].projection[j]*=sqrt(p[9]);
}

void bridgefit_apply(Guitar *g,const double *p) { apply_body(&g->body,p); }

/* Bare body stiffness = diag(k) + GG'. Last three columns are the three
 * physical action sites on the saddle, halfway between neighbouring strings.
 * The outer pair double as measurement sites for the two accelerometers. */
void bridgefit_terms(const double *p,double *a) {
    Body body;
    body_init(&body,dt);
    apply_body(&body,p);
    memset(a,0,sizeof(double)*SB_N*BF_COL);
    for(int n=0;n<SB_N;n++){
        double *q=a+BF_COL*n;
        q[0]=body.mass[n]; q[1]=body.stiff[n]; q[2]=drag_coefficient(&body,n);
        q[3]=sqrt(body.bulk)*body.area[n];
        if(n<SB_TOP) for(int j=0;j<3;j++)
            q[3+BF_R+j]=.5*(body.ports[2*j].w[n]+body.ports[2*j+1].w[n]);
    }
    for(int i=0;i<SB_JOINTS;i++) for(int j=0;j<SB_LEGS;j++)
        a[body.joints[i].id[j]*BF_COL+4+i]+=body.joints[i].projection[j];
}

/* Independent verification using the forward time step, never used for
 * audio generation. Columns are centered velocities at bass / treble, plus
 * the staggered energy of the isolated body. */
void bridgefit_probe(const double *p,int site,int n,const double *force,double *out) {
    Body b;
    body_init(&b,dt);
    apply_body(&b,p);
    double before[2]={0}, loads[SB_PORTS]={0};
    for(int k=0;k<n;k++,out+=3) {
        loads[2*site]=loads[2*site+1]=.5*force[k];
        body_step(&b,loads);
        for(int j=0;j<2;j++) {
            double after=.5*(body_vel(&b,4*j)+body_vel(&b,4*j+1));
            out[j]=.5*(before[j]+after);
            before[j]=after;
        }
        out[2]=body_energy(&b);
    }
}
