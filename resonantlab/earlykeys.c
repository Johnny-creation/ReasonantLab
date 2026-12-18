/* Early keyboard laboratory, SI. The only clocked command is finger travel.
 * Each wire is divided by a moving material point, not by a pitch selection.
 * Fixed-interface Ritz reduction with exact mass coupling between ends and
 * interior modes (two constraint shapes + sinusoids). The clavichord tangent
 * may press, bounce or detach. No frequency lookup or recorded signal. */
#include <stddef.h>
#include <math.h>
#include <string.h>
enum {N=51,P=30,M=28,TRACE=13,NS=25};
static const double pi=3.141592653589793;
typedef struct {
    double a[M],v[M],k2[M],k4ei[M],drag[M],mz[M],mb[M],wz[M],wb[M],ext[M];
    double mu,ea,T,z,bvz,vz,y0,mzz,mzb,inv0,inv1,span[2],pull,unload;
    int nm,left;
} Line;
typedef struct {
    Line l[2];
    double x,v,ratio,b,vb,mb,phi[P],diam,flex,open;
    int escaped;
} Course;
typedef struct {
    double dt,gap,mk,ck,lp,bend,overlap,kt,ct,couple;
    int clav,sub;
    Course key[N];
    double z[P],v[P],w2[P],drag[P],iv[P],rad[P],filtered[3],alpha;
} Keys;

size_t early_size(void){return sizeof(Keys);}
void early_init(Keys *g,int clav,int sub,const double *opt,const double *rows,const double *plate,const double *shape) {
    memset(g,0,sizeof(Keys));g->clav=clav;g->sub=sub;
    double dt=g->dt=1./(48000*sub);
    g->gap=opt[0];g->mk=opt[1];g->ck=opt[2];g->lp=opt[3];
    g->bend=3.*opt[4]*opt[5]*pow(opt[6],3)/12.;
    g->overlap=opt[7];g->kt=opt[8];g->ct=opt[9];g->couple=opt[10];
    g->alpha=1.-exp(-2*pi*14500.*dt);
    for(int k=0;k<P;k++,plate+=4){
        g->w2[k]=plate[0];g->drag[k]=plate[1];g->iv[k]=1./plate[2];g->rad[k]=plate[3];
    }
    for(int i=0;i<N;i++,rows+=9){
        Course *s=g->key+i;
        s->ratio=rows[0];s->diam=rows[1];s->mb=clav?.0011:.0016;
        memcpy(s->phi,shape+i*P,P*sizeof(double));
        for(int w=0;w<2;w++){
            Line *l=s->l+w;
            l->mu=rows[2];l->ea=rows[3];l->T=rows[5]*((clav&&w)?rows[6]:1.);
            l->span[0]=rows[7];l->span[1]=rows[8];
            l->inv0=1./rows[7];l->inv1=1./rows[8];
            int bridge=clav||!w;
            double mb=0.;
            for(int p=0;p<2;p++){
                double h=l->span[p],m=l->mu*h;
                l->mzz+=m/3.;
                if(p&&bridge){l->mzb+=m/6.;mb+=m/3.;}
                for(int n=1;n<=(p?18:10);n++){
                    double a=pi*n,k=a/h,sign=n%2?1.:-1.;
                    double omega2=(l->T*k*k+rows[4]*k*k*k*k)/l->mu;
                    if(omega2>4*pi*pi*6500.*6500.)break;
                    int j=l->nm++;
                    l->k2[j]=k*k;l->k4ei[j]=rows[4]*k*k*k*k;
                    l->ext[j]=h*k*k*.25;
                    l->drag[j]=2.5+4.2e-8*omega2+(clav&&!p?620.:0.);
                    l->mz[j]=m*(p?1.:sign)/a;
                    l->mb[j]=(p&&bridge)?m*sign/a:0.;
                    l->wz[j]=2.*l->mz[j]/m;l->wb[j]=2.*l->mb[j]/m;
                    l->mzz-=l->mz[j]*l->wz[j];l->mzb-=l->mz[j]*l->wb[j];mb-=l->mb[j]*l->wb[j];
                }
                if(!p)l->left=l->nm;
            }
            s->mb+=mb;
        }
    }
}
static inline double extension(const Line *l,double b){
    double x=.5*(l->z*l->z*l->inv0+(l->z-b)*(l->z-b)*l->inv1);
    for(int i=0;i<l->nm;i++)x+=l->ext[i]*l->a[i]*l->a[i];
    return x;
}
static inline double force(Line *l,double tension,double b,double damp,double *fb,double dt){
    double fz=-tension*(l->z*l->inv0+(l->z-b)*l->inv1);
    double f=tension*(l->z-b)*l->inv1;
    double inv=1./l->mu;
    for(int n=0;n<l->nm;n++){
        double acc=-(l->k2[n]*tension+l->k4ei[n])*inv*l->a[n]-(l->drag[n]+damp)*l->v[n];
        l->v[n]+=dt*acc;
        fz-=l->mz[n]*acc;
        f-=l->mb[n]*acc;
    }
    *fb+=f;
    return fz;
}
static inline void move(Line *l,double dz,double db,double dt){
    l->vz+=dz;l->z+=dt*l->vz;
    for(int n=0;n<l->nm;n++){
        l->v[n]-=l->wz[n]*dz+l->wb[n]*db;
        l->a[n]+=dt*l->v[n];
    }
}
static inline double clamp(double x,double left,double right){return fmax(left,fmin(right,x));}
static inline void update(Keys *g,Course *s,double cmd,double vel,double *out,double *load){
    double dt=g->dt;
    const int clav=g->clav;
    double def=cmd*s->ratio-s->x;
    /* Compliant prescribed fingertip coupled to reflected key mass. */
    const double spring=clav?15000.:10600., loss=clav?11.:8.;
    double fk=spring*def+loss*vel*s->ratio;
    double ik=1./(g->mk+dt*(g->ck+loss+dt*spring));
    double freev=(s->v*g->mk+dt*fk)*ik;
    /* Local bridge foot pushing on the shared flexible plate. */
    double y=0.,vy=0.;
    for(int i=0;i<P;i++){y+=s->phi[i]*g->z[i];vy+=s->phi[i]*g->v[i];}
    double fp=120000.*(s->b-g->couple*y)+.94*(s->vb-g->couple*vy);
    for(int i=0;i<P;i++)load[i]+=s->phi[i]*(g->couple*fp);
    double fb=-fp,discard=0.;
    Line *u=s->l,*v=u+1;
    double dl=extension(u,s->b),dr=extension(v,clav?s->b:0.);
    double ex=u->ea/(u->span[0]+u->span[1]);
    double ta=u->T+ex*(clav?dl:dl+dr),tb=clav?v->T+ex*dr:ta;
    double felt=clav?0.:clamp(1.-s->x/.0014,0.,1.);
    double f1=force(u,ta,s->b,210.*felt,&fb,dt);
    double f2=force(v,tb,clav?s->b:0.,210.*felt,clav?&fb:&discard,dt);
    double c=clav?.024:.095*felt;
    double iu=1./(u->mzz+dt*c),iv=1./(v->mzz+dt*c);
    double pu=u->mzb*iu,pv=v->mzb*iv;
    double ib=1./(s->mb-pu*u->mzb-pv*v->mzb);
    f1-=c*u->vz;f2-=c*v->vz;
    double db=dt*ib*(fb-pu*f1-pv*f2);
    double va=u->vz+dt*iu*f1-pu*db,vb=v->vz+dt*iv*f2-pv*db;
    double uu=iu+pu*pu*ib,vv=iv+pv*pv*ib,uv=pu*pv*ib;
    double f=0.,h=0.,ga=s->x-g->gap-u->z,gb=s->x-g->gap-v->z;
    if(clav){
        /* Active-set solve of two one-sided contacts with ONE moving tangent. */
        double C=g->ct+dt*g->kt;
        double p=(ga+dt*(freev-va)>0.)?g->kt*ga+C*(freev-va):0.;
        double q=(gb+dt*(freev-vb)>0.)?g->kt*gb+C*(freev-vb):0.;
        const double A=1.+dt*C*(ik+uu),B=dt*C*(ik+uv),D=1.+dt*C*(ik+vv);
        if(p>0.&&q>0.&&p*D>q*B&&q*A>p*B){
            f=(p*D-q*B)/(A*D-B*B);h=(q*A-p*B)/(A*D-B*B);
        } else if(p*D>=q*B&&p>0.) f=p/A;
        else if(q>0.)h=q/D;
    }else{
        /* Inextensible Delrin blade. The touching lever arm grows as the string
         * moves away from the jack. Projected reach drops as 3 d^2 / 5L.
         * Vertical and lateral loads are the gradient of 3EI d^2 / (2 arm^3). */
        double arm=clamp(g->lp-g->overlap+v->z,.5*g->lp,g->lp);
        if(!s->escaped&&ga+dt*(freev-va)>0.){
            double K=g->bend/(arm*arm*arm),C=.012+dt*K;
            f=fmax(0.,(K*ga+C*(freev-va))/(1.+dt*C*(ik+uu)));
            double d=fmax(0.,ga+dt*(freev-va-dt*(ik+uu)*f));
            double reach=g->overlap-v->z-.6*d*d/arm;
            if(reach<=0.){
                /* Return tongue bypasses the wire until it is below it again. */
                s->escaped=1;out[7]+=1.;f=0.;
            }else{
                h=1.5*f*d/arm;
                s->flex=d;
            }
        }
        if(s->escaped){
            s->flex*=1.-dt*3600.;
            if(ga<-.00004-s->diam){s->escaped=0;out[8]+=1.;}
        }else if(f<=0.)s->flex=0.;
    }
    double normal=clav?f+h:f;
    s->v=freev-dt*ik*normal;
    s->x+=dt*s->v;
    if(s->x<0.){s->v=fmax(0.,s->v);s->x=0.;}
    s->vb+=db-dt*ib*(pu*f+pv*h);
    move(u,va-u->vz+dt*(uu*f+uv*h),s->vb-u->bvz,dt);
    move(v,vb-v->vz+dt*(vv*h+uv*f),s->vb-u->bvz,dt);
    u->bvz=s->vb;
    s->b+=dt*s->vb;
    out[0]+=(spring*(cmd*s->ratio-s->x)+loss*(vel*s->ratio-s->v))*s->ratio/(20*g->sub);
    out[1]=s->x;out[2]=s->v;
    out[3]=fmax(out[3],normal);out[4]+=normal*dt;
    out[5]=s->b;out[6]=s->flex;out[9]=ta;out[10]=u->z;out[11]=v->z;
    out[12]=(double)s->escaped;
}
int early_run(Keys *g,int n,const double *u,float *sound,double *dyn,double *plate) {
    int s=20*g->sub;double dt=g->dt;
    for(int i=0;i<n;i++,u+=N,dyn+=TRACE*N,plate+=P){
        double delta[N];
        for(int j=0;j<N;j++)delta[j]=u[N+j]-u[j];
        for(int p=0;p<s;p++){
            double w=(double)p/s,load[P]={0};
            for(int j=0;j<N;j++)
                update(g,g->key+j,u[j]+delta[j]*w,delta[j]*2400.,dyn+TRACE*j,load);
            double air=0.;
            for(int j=0;j<P;j++){
                double a=g->iv[j]*load[j]-g->drag[j]*g->v[j]-g->w2[j]*g->z[j];
                g->v[j]+=dt*a;g->z[j]+=dt*g->v[j];
                air+=a*g->rad[j];
            }
            for(int j=0;j<3;j++){
                g->filtered[j]+=g->alpha*(air-g->filtered[j]);air=g->filtered[j];
            }
            if(!isfinite(air)||fabs(air)>1.e5)return i+1;
            if((p+1)%g->sub==0)*sound++=(float)air;
        }
        memcpy(plate,g->z,sizeof(g->z));
    }
    return 0;
}
void early_observe(const Keys *g,double *out){
    for(int i=0;i<N;i++)for(int k=0;k<2;k++){
        const Course *s=g->key+i;const Line *l=s->l+k;
        for(int r=0;r<2;r++)for(int j=0;j<NS;j++){
            double x=j/(NS-1.),z=r?l->z*(1.-x)+((!k||g->clav)?s->b*x:0.):l->z*x;
            int from=r?l->left:0,to=r?l->nm:l->left;
            for(int a=from;a<to;a++)z+=l->a[a]*sin(pi*(a-from+1)*x);
            *out++=z;
        }
    }
}
