/* Three independently resonant reeds sharing one gourd. The melody pipe
 * carries seven finger vents and two permanent tuning vents. Each drone
 * ends in a sliding stopper, retaining compression in its sealed column. */
#include "sheng.c"
#define STEMS 3
#define HOLES 9
#define GRID 12
#define NC 11

typedef struct {
    Pipe src;
    Line segment[GRID];
    Vent port[HOLES];
    double slot, y0, shutter, speed;
    int n, holes, node[HOLES];
} Stem;
typedef struct {
    Instrument air;
    Stem stem[STEMS];
    double C,L,R,feedback,pressure,feed;
} Gourd;
size_t gourd_size(void) { return sizeof(Gourd); }

/* Each row in the table describes a cylindrical branch in SI units.
 * hole rows: x, radius, chimney height, distance to receiver. */
int gourd_init(Gourd *s,const double *cfg,const double *data,const double *holes) {
    memset(s,0,sizeof(*s));
    Instrument *w=&s->air;
    w->fs=cfg[0];w->rho=cfg[1];w->c=cfg[2];w->loss_scale=1;
    s->C=2*w->fs*cfg[3]/(w->rho*sq(w->c));
    s->R=cfg[4];s->L=2*w->fs*cfg[5];s->feedback=cfg[6];
    const double pole[4]={120,700,3200,30000};
    for(int i=0;i<4;i++) w->lp[i]=PI*pole[i]/(w->fs+PI*pole[i]);
    for(int k=0;k<STEMS;k++,data+=10) {
        Stem *b=&s->stem[k];Pipe *p=&b->src;
        b->holes=k?0:HOLES;
        const double length=data[0],r=data[1];
        p->Z=w->rho*w->c/(PI*r*r);p->Y=1/p->Z;
        p->m=data[2];p->k=data[3];p->h=data[4];
        p->area=data[5];p->perimeter=data[6];b->y0=data[7];b->slot=data[8];
        double x=0;
        for(int i=0;i<b->holes;i++) {
            const double *h=holes+4*i;
            if(h[0]>x) {
                if(init_line(w,&b->segment[b->n++],h[0]-x,r)) return 1;
                x=h[0];
            }
            Vent *v=&b->port[i];b->node[i]=b->n;
            v->area=PI*h[1]*h[1];
            v->Z0=2*w->fs*w->rho*(.5*h[2]+.48*h[1])/v->area;
            v->Z1=w->fs*w->rho*h[2]/v->area;
            v->Zc=.5*w->rho*sq(w->c)/(w->fs*v->area*h[2]);
            v->R=.002*w->rho*w->c/v->area;
            outlet(w,&v->radiation,h[1],.68,h[3]);
            if(v->radiation.delay>=RING-1) return 2;
        }
        if(init_line(w,&b->segment[b->n++],length-x,r)) return 3;
        outlet(w,&p->end,r,.6133,data[9]);
        if(p->end.delay>=RING-1) return 4;
    }
    return 0;
}

static void column(Instrument *w,Stem *b,const double *u,int k,int probe) {
    Pipe *p=&b->src;
    Line *a=&b->segment[0];
    p->back=2*incoming(w,a,&a->left,0.);
    double f=incoming(w,a,&a->right,0.);
    int i=0;
    for(int j=1;j<b->n;j++) {
        Line *c=&b->segment[j];
        double back=incoming(w,c,&c->left,0.);
        double Y=2*p->Y,B=(f+back)*Y;
        int first=i;
        while(i<b->holes && b->node[i]==j) {
            Vent *v=&b->port[i];
            load_vent(w,v,i<7?u[1+i]:1.,0.,probe);
            Y+=v->g;B-=v->b;i++;
        }
        double pressure=B/Y;
        for(int l=first;l<i;l++) update_vent(w,&b->port[l],pressure);
        a->left.history[w->head]=pressure-f;
        c->right.history[w->head]=pressure-back;
        f=incoming(w,c,&c->right,0.);a=c;
    }
    double open=k?u[k+7]:1.;
    if(!w->started) b->shutter=open;
    double rate=2*PI*78./w->fs;
    b->speed+=rate*(open-b->shutter-1.87*b->speed);
    b->shutter=unit(b->shutter+rate*b->speed);
    /* Reciprocal area transformer. A sealed drone still reflects all
     * incident pressure, feeding that pressure back to its reed. */
    double h=sqrt(b->shutter);
    double q=(2*f*h+p->end.Z*p->end.q)/(p->Z*h*h+p->end.Z);
    a->left.history[w->head]=f-p->Z*h*q;
    emit(w,&p->end,q,h*q);
}

static void free_slot(Stem *b,double fs,double leak) {
    Pipe *p=&b->src;
    double m=2*fs*p->m;
    double z=m+p->h+.5*p->k/fs;
    p->a=(m*p->v-p->k*p->x)/z;
    p->b=p->area/z;
    double mid=p->x+.5*(p->a+p->b*p->dp)/fs;
    /* As-cut tongue is raised only in its tip region. Project the rest
     * gap on the effective edge length. Saturate at the finite slot area. */
    double area=p->perimeter*(hypot(mid+b->y0,.000030)-.000030);
    p->g=(leak*1.e-6+area/hypot(1.,area/b->slot))*sqrt(2./1.204);
}

int gourd_run(Gourd *s,int frames,const double *ctrl,double *audio,double *summary,
              double *tracks,double *openings,int probe,double *response,int monitor,double *diag) {
    Instrument *w=&s->air;
    int count=(int)(w->fs/2400);
    if(probe>STEMS || monitor>STEMS) return -1;
    for(int i=0;i<frames;i++,ctrl+=NC,summary+=TRACK,tracks+=STEMS*OBS,openings+=9) {
        memset(summary,0,sizeof(double)*TRACK);
        memset(tracks,0,sizeof(double)*STEMS*OBS);
        double energy=0.,balance=0.;
        for(int j=0;j<count;j++) {
            double t=(j+.5)/count,u[NC];
            for(int a=0;a<NC;a++) u[a]=ctrl[a]+t*(ctrl[NC+a]-ctrl[a]);
            for(int a=0;a<STEMS;a++) {
                Stem *b=&s->stem[a];Pipe *p=&b->src;
                if(probe && a+1!=probe) continue;
                column(w,b,u,a,probe);
                if(probe) {
                    double injection=w->started?0:p->Z;
                    *response++=p->back+injection;
                    b->segment[0].right.history[w->head]=.5*p->back+injection;
                } else free_slot(b,w->fs,u[10]);
            }
            if(!probe) {
                double Y=1./(s->L+s->R);
                double base=(u[0]+s->L*s->feed)*Y;
                double press=s->pressure,total=0.;
                for(int pass=0;pass<4;pass++) {
                    total=0.;
                    for(int a=0;a<STEMS;a++) total+=flow(&s->stem[a].src,press,s->feedback);
                    if(pass<3) press=(base+s->C*s->pressure-total)/(s->C+Y);
                }
                double q=base-Y*press,drift=s->C*(press-s->pressure)+total-q;
                s->feed=2*q-s->feed;s->pressure=2*press-s->pressure;
                double speed=0.;energy=0.;
                for(int a=0;a<STEMS;a++) {
                    Stem *b=&s->stem[a];Pipe *p=&b->src;
                    b->segment[0].right.history[w->head]=.5*p->back+p->Z*p->q;
                    double mid=p->a+p->b*p->dp;
                    double e=.5*(p->m*sq(p->v)+p->k*sq(p->x));
                    p->x+=mid/w->fs;p->v=2*mid-p->v;
                    double f=.5*(p->m*sq(p->v)+p->k*sq(p->x));
                    energy+=f;speed+=sq(mid);
                    balance+=f-e-(p->area*p->dp*mid-p->h*mid*mid)/w->fs;
                    double *v=tracks+a*OBS;
                    v[0]=p->x;v[1]+=mid/count;v[2]+=(p->back+p->Z*p->q)/count;
                    v[3]+=p->q/count;v[4]+=p->end.last_flow/count;v[5]=b->shutter;
                }
                if(monitor) {
                    Pipe *p=&s->stem[monitor-1].src;
                    *diag++=p->x;*diag++=p->back+p->Z*p->q;
                }
                for(int a=0;a<7;a++) openings[a]=unit(s->stem[0].port[a].opening);
                for(int a=0;a<2;a++) openings[7+a]=s->stem[1+a].shutter;
                summary[0]+=(u[0]-press)/count;summary[1]+=sqrt(speed/STEMS)/count;
                summary[2]+=press/count;summary[3]+=q/count;summary[4]+=total/count;
                summary[5]=lower(summary[5],fabs(drift));
            }
            double value=mic(w);
            if((j+1)%(count/20)==0)*audio++=value;
            w->started=1;
        }
        if(!isfinite(energy)||energy>.1||fabs(s->pressure)>1e6) return i+1;
        summary[6]=energy;summary[7]=balance;
    }
    return 0;
}
