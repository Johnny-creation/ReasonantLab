/* Curved fretted lutes and a four-pole, dual-coil electric bass.
   Coordinates x bridge->nut, y across the fan, z up in controls, down in PDE.
   Only numerical line/port operators and physical constants come from bowed.c. */
#include "bowed.c"
#define CH 8
#define NF 24
#define NM 80
#define IN 11
#define OUT 19
#define NCOLS 14
typedef struct{
    String r;
    double y0,y1,H0,H1,clear0,clear1,tail,base,load,foot,anchor;
    double axial,adot,om,mi,tw,spin,wt,ri,groove,rib,slip[2][2];
    Port fret[NF],coil[2];
} Neck;
typedef struct{
    int n,nf,nm,sub,electric;
    double L,dt,cavity,R,Le,C,Rpot,damp,flux,blend;
    double fret_x[NF],port[NM][12],q[NM],v[NM],coilV[2],current[2],lp[4];
    double pick[3],vel[3],driver[3],mass,grip,dash;
    int started;
    Neck w[CH];
} Lute;
size_t lute_size(void){return sizeof(Lute);}
int lute_setup(Lute*s,const double*cfg,const double*row,const double*plate,const double*frets){
    memset(s,0,sizeof(*s));
    s->n=(int)cfg[0];s->L=cfg[1];s->nf=(int)cfg[2];s->nm=(int)cfg[3];s->sub=(int)cfg[4];s->electric=(int)cfg[5];
    s->dt=1./(s->sub*FS);s->R=cfg[6];s->Le=cfg[7];s->C=cfg[8];s->Rpot=cfg[9];s->flux=cfg[10];
    s->mass=cfg[11];s->grip=cfg[12];s->dash=cfg[13];s->damp=cfg[14];
    if(s->n>CH||s->n<1||s->nf>NF||s->nm>NM)return 1;
    memcpy(s->port,plate,12*s->nm*sizeof(double));memcpy(s->fret_x,frets,s->nf*sizeof(double));
    for(int j=0;j<s->n;j++,row+=18){
        Neck*b=&s->w[j];String*r=&b->r;
        b->y0=row[0];b->y1=row[1];b->H0=row[2];b->H1=row[3];
        b->clear0=row[4];b->clear1=row[5];r->mu=row[6];r->r=row[7]/2;
        r->T=b->base=row[8];r->EI=row[9];r->EA=row[10];b->tail=row[11];b->groove=row[12];b->rib=row[13];
        double a=r->T/r->mu/sq(96000.),h=r->EI/r->mu/sq(96000.);
        Line*l=&r->y;
        l->n=(int)fmin(220.,floor(.74*s->L/sqrt(.5*(a+sqrt(a*a+16*h)))));
        if(l->n<8)return 2;
        l->dx=s->L/l->n;l->step_mass=s->dt/(l->dx*r->mu);l->bend=r->EI/pow(l->dx,3.);
        l->damping=2.*s->dt*row[14]*s->damp;l->viscosity=2.*s->dt*row[15]*s->damp/sq(l->dx);
        r->z=*l;
        b->mi=2./(r->mu*s->L);b->om=PI/s->L*sqrt(r->EA/r->mu);
        b->ri=b->mi*1.55;b->wt=b->om*.54;
        if(b->om*s->dt>1.3)return 3;
        for(int i=0;i<s->nf;i++)b->fret[i]=port(l,s->fret_x[i],.00068);
        for(int i=0;i<2;i++)b->coil[i]=port(l,row[16+i],.0135);
    }
    return 0;
}
static inline double lerp(double a,double b,double t){return a+(b-a)*t;}
static inline double strike(Lute*s,Neck*b,int j,const double*p,const double*v,int finger,double*rtn){
    String*r=&b->r;
    double x=p[0],u=x/s->L,yc=lerp(b->y0,b->y1,u);
    double *hist=b->slip[finger];
    if(p[3]<1e-9 || u<.018 || u>.998 || fabs(p[1]-yc)>.025){
        hist[0]=hist[1]=0;return 0.;
    }
    Port pos=port(&r->z,x,finger?.0036:.00065);
    double sy=(b->y1-b->y0)/s->L+(r->y.q[pos.i+1]-r->y.q[pos.i])/r->y.dx;
    double sz=(b->H0-b->H1)/s->L+(r->z.q[pos.i+1]-r->z.q[pos.i])/r->z.dx;
    double dy=yc+at(r->y.q,pos)-p[1],dz=p[2]-lerp(b->H0,b->H1,u)+at(r->z.q,pos);
    double D=p[3]+r->r,rad2=dy*dy+dz*dz;
    if(rad2>sq(D+b->rib)||rad2<1.e-19){hist[0]=hist[1]=0.;return 0.;}
    double rad=sqrt(rad2),ny=dy/rad,nz=dz/rad;
    double geom=sin(PI*u);
    double ry=v[1]-at(r->y.v,pos)-sy*v[0],rz=-v[2]-at(r->z.v,pos)-sz*v[0];
    double vx=v[0]-b->adot*geom,spin=b->spin*geom;
    double slope=0.;
    if(b->rib>0.){
        double phase=2*PI*(x-b->axial*geom)/b->groove+atan2(dy,dz)-b->tw*geom/r->r;
        D+=b->rib*cos(phase);
        slope=-b->rib*2*PI/b->groove*sin(phase);
    }
    double gap=D-rad;
    if(gap<=0.){hist[0]=hist[1]=0.;return 0.;}
    double k=finger?8600.:11200.,c=(finger?.52:.21)+s->dt*k;
    double Y=compliance(&r->y,pos)+(finger?0.:s->dt/s->mass);
    double Ya=sq(geom)*s->dt*b->mi,Yr=sq(geom)*s->dt*b->ri;
    double F=fmax(0.,(k*gap+c*(ny*ry+nz*rz+slope*vx))/(1+c*(Y+slope*slope*Ya)));
    double vt=nz*ry-ny*rz-spin;
    double kt=.41*k,B=.25*c+kt*s->dt;
    double ft=(kt*hist[0]+B*vt)/(1+B*(Y+Yr));
    double fx=(kt*hist[1]+B*(vx-Ya*slope*F))/(1+B*Ya);
    double mag=sqrt(ft*ft+fx*fx);
    double bound=F*(finger?.88:.315)*(.77+.23/(1.+(vt*vt+vx*vx)/.0016));
    if(mag>bound){ft*=bound/mag;fx*=bound/mag;}
    hist[0]+=s->dt*(ft-kt*hist[0])/B;hist[1]+=s->dt*(fx-kt*hist[1])/B;
    double shear=fx+slope*F,fy=ny*F+nz*ft,fz=nz*F-ny*ft;
    push(&r->y,pos,fy+sy*shear);push(&r->z,pos,fz+sz*shear);
    b->adot+=s->dt*geom*b->mi*shear;b->spin+=s->dt*geom*b->ri*ft;
    rtn[0]-=shear-sy*fy-sz*fz;rtn[1]-=fy+sy*shear;rtn[2]+=fz+sz*shear;
    return F;
}
static inline void stops(Lute*s,Neck*w,double*out){
    String*r=&w->r;
    double f=0.;
    for(int t=0;t<s->nf;t++){
        Port p=w->fret[t];
        double gap=lerp(w->clear0,w->clear1,s->fret_x[t]/s->L);
        double z=at(r->z.q,p)-gap,v=at(r->z.v,p);
        if(z+s->dt*v<=0.)continue;
        double C=.41+2.5e5*s->dt,Y=compliance(&r->z,p);
        double force=fmax(0.,(2.5e5*z+C*v)/(1.+Y*C));
        push(&r->z,p,-force);
        push(&r->y,p,clip(-mid(&r->y,p)/(.5*Y+.01),.125*force));
        if(force>0.)out[4]=fmax(out[4],t+1);
        f+=force;
    }
    out[5]=fmax(out[5],f);out[6]+=f*s->dt;
}
static inline double pair_tap(Lute*s,Neck*a,Neck*b){
    Line*ay=&a->r.y,*by=&b->r.y;
    if(fabs(b->y0-a->y0)>.006)return 0.;
    double peak=0,D=a->r.r+b->r.r;
    for(int i=1;i<ay->n;i++){
        double u=(double)i/ay->n;
        double sep=lerp(b->y0-a->y0,b->y1-a->y1,u)-ay->q[i];
        if(sep>.009)continue;
        Port p=port(by,s->L*u,0.);
        double dy=sep+at(by->q,p);
        if(fabs(dy)>=D)continue;
        double dz=lerp(a->H0-b->H0,a->H1-b->H1,u)+at(b->r.z.q,p)-a->r.z.q[i];
        double d=sqrt(dy*dy+dz*dz);
        if(d>=D||d<1e-12)continue;
        double ny=dy/d,nz=dz/d;
        double speed=(ay->v[i]-at(by->v,p))*ny+(a->r.z.v[i]-at(b->r.z.v,p))*nz;
        double C=.37+1.e5*s->dt;
        double f=fmax(0.,(1.e5*(D-d)+C*speed)/(1+C*(ay->step_mass+compliance(by,p))));
        ay->v[i]-=ay->step_mass*ny*f;a->r.z.v[i]-=ay->step_mass*nz*f;
        push(by,p,ny*f);push(&b->r.z,p,nz*f);peak=fmax(peak,f);
    }
    return peak;
}
/* Signed flux gradient at two finite pole apertures, plus reaction of the
   load current. Each RLC load is implicit in its own current and voltage. */
static void coil_step(Lute*s,int t,double*out){
    double emf=0.,grad[CH];
    for(int j=0;j<s->n;j++){
        Neck*w=s->w+j;Port p=w->coil[t];
        double gap=fmax(.00055,.004-at(w->r.z.q,p));
        grad[j]=s->flux*pow(w->r.r/.00078,.58)*sq(.006/(.002+gap));
        emf+=grad[j]*at(w->r.z.v,p);
        if(gap<.0008){
            double d=at(w->r.z.q,p)-.00345;
            if(d>0.)push(&w->r.z,p,-d*84000./(1.+84000.*s->dt*compliance(&w->r.z,p)));
        }
    }
    double R=s->R+s->Le/s->dt,Y=1./s->Rpot+s->C/s->dt;
    double V=(emf+s->Le*s->current[t]/s->dt+R*s->C*s->coilV[t]/s->dt)/(1.+R*Y);
    s->current[t]=V*Y-s->C*s->coilV[t]/s->dt;s->coilV[t]=V;
    for(int j=0;j<s->n;j++)push(&s->w[j].r.z,s->w[j].coil[t],-grad[j]*s->current[t]);
    out[13+t]=V;out[15+t]=s->current[t];out[17+t]=emf;
}
static double plate_step(Lute*s){
    double pickup=0.;
    for(int k=0;k<s->nm;k++){
        const double *p=s->port[k];double f=0.;
        for(int j=0;j<s->n;j++)f+=p[4+j]*s->w[j].load;
        double a=f-p[0]*s->q[k]-p[1]*s->v[k];
        s->v[k]+=a*s->dt;s->q[k]+=s->v[k]*s->dt;
        pickup+=p[2]*a;
    }
    for(int j=0;j<s->n;j++){
        Neck*b=&s->w[j];
        double y=0.;
        for(int k=0;k<s->nm;k++)y+=s->q[k]*s->port[k][4+j];
        b->foot=y;
    }
    return .0958*pickup;
}
int lute_run(Lute*s,int n,const double*ctrl,double*pcm,double*obs,double*rows,double*shapes,double*modal){
    for(int it=0;it<n;it++,ctrl+=IN,obs+=OUT,rows+=s->n*NCOLS){
        double u[IN],rate[IN];
        for(int j=0;j<IN;j++)rate[j]=(ctrl[j+IN]-ctrl[j])*2400.;
        if(ctrl[3]<=0.)s->started=0;
        for(int k=0;k<20;k++){
            double wave=0.;
            for(int z=0;z<s->sub;z++){
                int l=k*s->sub+z;
                double alpha=(double)l/(20*s->sub),h=s->dt;
                for(int i=0;i<IN;i++)u[i]=lerp(ctrl[i],ctrl[i+IN],alpha);
                if(!s->started&&u[3]>0.){
                    memcpy(s->pick,u,3*sizeof(double));memset(s->vel,0,sizeof(s->vel));s->started=1;
                }
                double pick[4]={0,0,0,u[3]},free_v[3]={0};
                for(int d=0;d<3;d++){
                    pick[d]=s->pick[d];
                    s->driver[d]=(u[d]-pick[d])*s->grip+(rate[d]-s->vel[d])*s->dash;
                    free_v[d]=s->vel[d]+h*s->driver[d]/s->mass;
                }
                double force[6]={0};
                for(int j=0;j<s->n;j++){
                    Neck*w=s->w+j;String*r=&w->r;double*row=rows+j*NCOLS;
                    r->z.q[0]=w->foot;r->y.q[0]=.075*w->foot;
                    double delta=extension(r)-w->tail*w->foot;
                    r->tension=w->base+r->EA*delta/s->L;
                    if(!(r->tension>0.&&r->tension<w->base*2.2))return it+1;
                    w->load=kick(&r->z,r->tension)+.075*kick(&r->y,r->tension)+w->tail*(r->tension-w->base);
                    w->adot+=h*(-sq(w->om)*w->axial-83.*w->adot);
                    w->spin+=h*(-sq(w->wt)*w->tw-146.*w->spin);
                    double right=strike(s,w,j,pick,free_v,0,force);
                    double left=strike(s,w,j,u+4,rate+4,1,force+3);
                    row[0]=fmax(row[0],right);row[1]+=right*h;
                    row[2]=fmax(row[2],left);row[3]+=left*h;
                    stops(s,w,row);
                    if(u[9]>0.){
                        Port pp=port(&r->z,u[8],.009);
                        double Y=compliance(&r->z,pp),C=3.*u[9]/(1.+Y*3.*u[9]);
                        push(&r->z,pp,-at(r->z.v,pp)*C);push(&r->y,pp,-at(r->y.v,pp)*C);
                    }
                }
                for(int j=1;j<s->n;j++){
                    double f=pair_tap(s,s->w+j-1,s->w+j);
                    double *a=rows+(j-1)*NCOLS;
                    a[7]=fmax(a[7],f);a[7+NCOLS]=fmax(a[7+NCOLS],f);
                }
                if(s->electric){coil_step(s,0,obs);coil_step(s,1,obs);}
                for(int j=0;j<s->n;j++){
                    Neck*w=s->w+j;
                    drift(&w->r.y,h);drift(&w->r.z,h);
                    w->axial+=h*w->adot;w->tw+=h*w->spin;
                }
                for(int d=0;d<3;d++){
                    if(s->started){
                        s->vel[d]=free_v[d]+h*force[d]/s->mass;
                        s->pick[d]+=h*s->vel[d];
                    }
                    obs[d]+=force[d]/(20*s->sub);obs[3+d]+=force[3+d]/(20*s->sub);
                    obs[6+d]=s->pick[d];obs[9+d]=s->driver[d];
                }
                double p=plate_step(s);
                if(s->electric)p=(s->coilV[0]*(1.-u[10])+s->coilV[1]*u[10]);
                /* AC coupled front end, three analogue low-pass sections. */
                s->lp[3]+=(1.-exp(-h*94.248))*(p-s->lp[3]);
                p-=s->lp[3];
                for(int d=0;d<3;d++){s->lp[d]+=(1.-exp(-h*116238.9))*(p-s->lp[d]);p=s->lp[d];}
                wave+=p;
            }
            if(!isfinite(wave))return it+1;
            *pcm++=wave/s->sub;
        }
        double power=0.;
        for(int j=0;j<s->n;j++){
            Neck*w=s->w+j;String*r=&w->r;double*row=rows+j*NCOLS;
            row[8]=r->tension;row[9]=w->foot;row[10]=w->load;row[11]=w->tw/r->r;row[12]=w->axial;
            double vv=0.;for(int i=1;i<r->y.n;i++)vv+=sq(r->y.v[i])+sq(r->z.v[i]);
            row[13]=.5*r->mu*r->y.dx*vv;power+=row[13];
            for(int i=0;i<41;i++){
                double x=i*r->y.n/40.;int k=(int)x;if(k==r->y.n)k--;
                *shapes++=lerp(r->y.q[k],r->y.q[k+1],x-k);
                *shapes++=lerp(r->z.q[k],r->z.q[k+1],x-k);
            }
        }
        obs[12]=sqrt(power);
        memcpy(modal+it*s->nm,s->q,s->nm*sizeof(double));
    }
    return 0;
}
