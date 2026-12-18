/* Staggered stiff strings; prescribed rounded plucker; reciprocal board load.
   Local axes x along the string, y across courses, -z into the instrument.
   The frame is rotated for vertical harp strings. */
#include "bowed.c"

enum {NSTR=34,NP=96,NCTRL=9,NFIELD=13};
typedef struct {
    String s;
    double L,x0,y0,y1,z0,z1,pitch,rough,projection[3],angle;
    double qx[2],vx[2],axmass,om2;
    double load,bridge;
} Plucked;
typedef struct {
    int n,harp,sub;
    double h,k,contact,friction;
    Plucked course[NSTR];
    double modes[NP][NSTR+3],q[NP],v[NP],last;
} Player;

size_t player_size(void){return sizeof(Player);}

int player_init(Player *g,const double *d,const double *rows,const double *modes) {
    memset(g,0,sizeof(Player));
    g->n=(int)d[0];g->harp=(int)d[1];g->sub=(int)d[2];g->k=d[3];g->contact=d[4];
    g->friction=d[5];g->h=1./(FS*g->sub);
    if(g->n>NSTR || g->n<1)return 1;
    memcpy(g->modes,modes,sizeof(g->modes));
    for(int i=0;i<g->n;i++,rows+=16){
        Plucked *w=&g->course[i];
        w->L=rows[0];w->x0=rows[1];w->y0=rows[2];w->y1=rows[3];w->z0=rows[4];w->z1=rows[5];
        w->pitch=rows[11];w->rough=rows[12];memcpy(w->projection,rows+13,3*sizeof(double));
        String *r=&w->s;
        r->mu=rows[6];r->r=rows[7];r->T=r->tension=rows[8];r->EI=rows[9];r->EA=rows[10];
        /* Identical grid in timestep comparisons. Use both polarizations. */
        double c=r->T/(r->mu*FS*FS),b=r->EI/(r->mu*FS*FS);
        int n=(int)(.78*w->L/sqrt(.5*(c+sqrt(c*c+16*b))));
        if(n<5)return 2;
        if(n>(g->harp?64:168))n=g->harp?64:168;
        Line *l=&r->y;
        l->n=n;l->dx=w->L/n;l->step_mass=g->h/(r->mu*l->dx);
        l->bend=r->EI/(l->dx*l->dx*l->dx);
        l->damping=2.*g->h*(g->harp?.55:.82);
        l->viscosity=2.*g->h*(g->harp?.00165:.0024)/(l->dx*l->dx);
        r->z=*l;
        if(!g->harp){
            for(int j=0;j<=n;j++){
                double u=(double)j/n,y=w->y0+u*(w->y1-w->y0);
                double top=.0075-.002*sq(y/.080)-.0008*sin(PI*u);
                r->board[j]=w->z0+(w->z1-w->z0)*u-top-r->r;
            }
        }
        w->axmass=.5*r->mu*w->L;
        w->om2=r->EA/r->mu*sq(PI/w->L);
    }
    return 0;
}
static inline double contact_pick(Player *g,Plucked *w,const double *a,double by,double bz,
                           double *reaction,double dt) {
    if(a[3]<=0.)return 0.;
    double x=a[0]-w->x0;
    if(x<=0. || x>=w->L)return 0.;
    double cy=w->y0+(w->y1-w->y0)*x/w->L-a[1];
    if(fabs(cy)>.024)return 0.;
    String *r=&w->s;
    Port p=port(&r->y,x,.002);
    cy+=at(r->y.q,p);
    double cz=a[2]-w->z0-(w->z1-w->z0)*x/w->L+at(r->z.q,p);
    double dx=sqrt(cy*cy+cz*cz),R=a[3]+r->r;
    if(dx>=R)return 0.;
    double ny=dx>1.e-10?cy/dx:0.,nz=dx>1.e-10?cz/dx:1.;
    double y=by-at(r->y.v,p),z=bz-at(r->z.v,p);
    double Y=compliance(&r->y,p),k=g->k,C=.33+k*g->h;
    double f=fmax(0.,(k*(R-dx)+C*(ny*y+nz*z))/(1.+C*Y));
    double Ft=clip((nz*y-ny*z)/(Y+.09),.32*f);
    double fy=ny*f+nz*Ft,fz=nz*f-ny*Ft;
    push(&r->y,p,fy);push(&r->z,p,fz);
    reaction[0]-=dt*fy;reaction[1]+=dt*fz;
    return f;
}
static inline void stop(Player *g,Plucked *w,const double *a,double speed,
                        double *reaction,double *trace,double dt){
    String *r=&w->s;
    double h=g->h;
    /* Two axial degrees of freedom, excited by sliding friction. */
    for(int k=0;k<2;k++){
        double lift=.041*r->EA*(k+1.)*(PI/w->L)*w->bridge/w->axmass;
        w->vx[k]+=h*(lift-(k+1.)*(k+1.)*w->om2*w->qx[k]-225.*w->vx[k]);
    }
    double x=a[4],y=w->y0+(w->y1-w->y0)*x/w->L;
    if(a[6]>0. && x>0. && x<w->L && fabs(a[5]-y)<.006){
        double F=a[6]*(1.-sq((a[5]-y)/.006));
        Port p=port(&r->y,x,.005);
        double t=PI*x/w->L,c[2]={sin(t),sin(2.*t)};
        double ux=w->qx[0]*c[0]+w->qx[1]*c[1];
        double vx=w->vx[0]*c[0]+w->vx[1]*c[1];
        double Y=.5*compliance(&r->y,p);
        double phase=2.*PI*(x-ux)/w->pitch;
        /* Passage of winding relief through the contact patch. */
        double texture=w->rough*(1.-cos(phase));
        double slope=w->rough*(2.*PI/w->pitch)*sin(phase);
        double relative=speed-vx;
        double damping=.5+F*.45;
        double f=fmax(0.,(F+g->contact*texture+
                         damping*(slope*relative-mid(&r->z,p)))/(1.+Y*damping));
        double V=h*(sq(c[0])+sq(c[1]))/w->axmass;
        double tx=(relative-V*slope*f)/(V+.0014);
        double ty=(.05*a[7]-mid(&r->y,p))/(Y+.0022);
        double bound=g->friction*(.71+.29/(1.+sq(relative/.024)))*f;
        double ratio=fmin(1.,bound/sqrt(tx*tx+ty*ty+1.e-22));
        tx*=ratio;ty*=ratio;
        double axial=tx+slope*f;
        for(int k=0;k<2;k++)w->vx[k]+=h*c[k]*axial/w->axmass;
        push(&r->z,p,f);push(&r->y,p,ty);
        reaction[2]-=dt*ty;reaction[3]+=dt*f;reaction[4]-=dt*axial;
        trace[4]+=dt*f;trace[6]+=dt*axial;
        trace[9]+=h*fabs(tx*(relative-V*axial));
    }
    for(int k=0;k<2;k++)w->qx[k]+=h*w->vx[k];
    /* Unfretted lacquer contact at every line node. */
    Line *l=&r->z;
    for(int j=1;j<l->n;j++){
        double z=l->q[j]-r->board[j],v=.5*(l->prev[j]+l->v[j]);
        if(z+h*v<=0.)continue;
        double K=165000.,C=1.15+h*K;
        double f=fmax(0.,(K*z+C*v)/(1.+C*.5*l->step_mass));
        l->v[j]-=f*l->step_mass;
        double drag=clip(-(r->y.prev[j]+r->y.v[j])/(l->step_mass+.001),.15*f);
        r->y.v[j]+=l->step_mass*drag;
        trace[5]+=dt*f;
    }
}
static inline double plate_step(Player *g){
    double rate=0.,h=g->h,disp[NSTR]={0};
    for(int i=0;i<NP;i++){
        const double *b=g->modes[i];
        double f=0.;
        for(int j=0;j<g->n;j++)f+=b[3+j]*g->course[j].load;
        g->v[i]+=h*(f-2.*b[1]*g->v[i]-sq(b[0])*g->q[i]);
        g->q[i]+=h*g->v[i];rate+=b[2]*g->v[i];
        for(int j=0;j<g->n;j++)disp[j]+=b[3+j]*g->q[i];
    }
    for(int j=0;j<g->n;j++){
        Plucked*w=g->course+j;
        double dz=(disp[j]-w->bridge)/h;w->bridge=disp[j];
        w->s.y.q[0]=w->projection[0]*disp[j];w->s.y.v[0]=w->projection[0]*dz;
        w->s.z.q[0]=w->projection[1]*disp[j];w->s.z.v[0]=w->projection[1]*dz;
    }
    double audio=1.204/(4.*PI)*(rate-g->last)/h;
    g->last=rate;
    return audio;
}

int player_run(Player*g,int n,const double *u,double *audio,double *reaction,double *trace){
    const double dt=1./(20*g->sub),h=g->h;
    for(int tick=0;tick<n;tick++,u+=NCTRL,reaction+=5,trace+=NFIELD*g->n){
        double vy=2400.*(u[NCTRL+1]-u[1]),vz=-2400.*(u[NCTRL+2]-u[2]);
        double speed=2400.*(u[NCTRL+4]-u[4]);
        for(int frame=0;frame<20;frame++){
            double signal=0.;
            for(int step=0;step<g->sub;step++){
                double t=(frame*g->sub+step+.5)*dt,a[NCTRL];
                for(int j=0;j<NCTRL;j++)a[j]=u[j]+t*(u[NCTRL+j]-u[j]);
                for(int j=0;j<g->n;j++){
                    Plucked *w=g->course+j;
                    String*r=&w->s;
                    double *row=trace+j*NFIELD;
                    double dl=extension(r)-w->projection[2]*w->bridge;
                    r->tension=r->T+r->EA*dl/w->L;
                    if(!(r->tension>r->T*.60 && r->tension<r->T*1.55))return tick+1;
                    w->load=w->projection[0]*kick(&r->y,r->tension)+w->projection[1]*kick(&r->z,r->tension)
                            +w->projection[2]*(r->tension-r->T);
                    row[3]+=dt*contact_pick(g,w,a,vy,vz,reaction,dt);
                    if(!g->harp){
                        stop(g,w,a,speed,reaction,row,dt);
                        /* Projection of the axial end reaction onto the bridge. */
                        double axial=r->EA*(PI/w->L)*(w->qx[0]+2.*w->qx[1]);
                        w->load+=.041*axial-4.*sq(.041)*r->EA*w->bridge/w->L;row[12]+=dt*axial;
                    }
                    if(a[8]>0.){
                        Port p=port(&r->z,w->L*.2,.013);
                        double Y=.5*compliance(&r->z,p)+.35/a[8];
                        push(&r->z,p,-mid(&r->z,p)/Y);push(&r->y,p,-mid(&r->y,p)/Y);
                    }
                    drift(&r->y,h);drift(&r->z,h);
                    row[7]+=dt*w->load;
                }
                signal+=plate_step(g);
            }
            *audio++=signal/g->sub;
        }
        for(int j=0;j<g->n;j++){
            Plucked*w=g->course+j;String*r=&w->s;
            double *row=trace+j*NFIELD;
            row[0]=r->z.q[(int)(.33*r->z.n)];
            row[1]=r->y.q[(int)(.56*r->y.n)];
            row[2]=r->tension;row[8]=w->bridge;
            row[10]=mechanical(&r->y,h,r->T)+mechanical(&r->z,h,r->T);
            row[11]=w->qx[0];
            if(!isfinite(row[10]) || row[10]>6.)return tick+1;
        }
    }
    return 0;
}
void player_observe(const Player*g,double *shape,double *plate){
    for(int j=0;j<g->n;j++){
        const Plucked*w=g->course+j;
        for(int i=0;i<=64;i++){
            double t=i/64.,x=t*w->s.y.n;
            int k=(int)x;
            const double *y=w->s.y.q,*z=w->s.z.q;
            *shape++=w->qx[0]*sin(PI*t)+w->qx[1]*sin(2.*PI*t);
            *shape++=y[k]+(x-k)*(y[k+1]-y[k]);*shape++=-(z[k]+(x-k)*(z[k+1]-z[k]));
        }
    }
    memcpy(plate,g->q,sizeof(g->q));
}
