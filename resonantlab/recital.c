/* Six stiff strings, one soundboard and air plug. SI units.
   Modal coordinates on the strings use the moving saddle-to-fret line.
   Leapfrog, matched free dispersion, diagonal modal loss. No audio input. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#define FS 48000
#define NB 101
#define NS 42
#define N 6
#define EXPORT 800
#define PI 3.14159265358979323846
typedef struct {
  double x[NS],v[NS],a[NS],g[NS],k[NS],loss[NS],pick[NS],node[NS];
  double L,T,m,inv,bl,mu,ei,decay,loss2,pos,tip,speed,edge,kp,feed,fall,ctrl;
  int start,ev,mode,partial,mute,nextmute,cut,off,ramp,from,to;
} Wire;
static void geometry(Wire *s,double l){
  s->L=l; s->m=l*s->mu*.5; s->inv=1./sqrt(s->m);
  s->bl=1.-s->pos/l;
  for(int i=0;i<NS;i++){
    double n=(i+1)*PI, k=n/l, w=k*sqrt((s->T+s->ei*k*k)/s->mu);
    double c=2*FS*sin(.5*fmin(w,2*PI*16000)/FS);
    s->k[i]=c*c;
    s->g[i]=2*sqrt(s->m)/n;
    s->loss[i]=s->decay+s->loss2*pow(w/(2*PI*1000),2)+fmax(0.,w/(2*PI)-12000)*.3;
    double width=(s->mode==0?.00135:.0011);
    s->pick[i]=sin(k*s->pos)*s->inv*exp(-.5*k*k*width*width)*fmin(1.,fmax(0.,(15800-w/(2*PI))/3000.));
    s->node[i]=s->partial>1?pow(sin(n/s->partial),2):0;
  }
}
static void init(Wire*s,const double *p){
  s->mu=p[0];s->ei=p[1];s->T=p[2];s->decay=p[3];s->loss2=p[4];
  s->start=-99999;s->ev=-1;s->off=1;s->mute=2147483646;s->nextmute=s->mute;
  s->to=0;geometry(s,p[5]);
}
static void arm(Wire*s,const double*e,int i,int t){
  s->mode=(int)e[3];s->partial=(int)e[4];s->pos=e[5];
  s->edge=e[6];s->speed=e[7];s->kp=e[8];s->fall=e[9];s->ctrl=e[7];
  s->feed=0;s->tip=-.0028;s->start=t;s->ev=i;s->off=0;s->ramp=0;
  s->mute=e[10];s->nextmute=e[11];s->from=s->to;s->to=e[2];
  if(s->from!=s->to && s->mode!=3){
    /* Finger closes on a damped segment. Remaining strings and top are not reset. */
    for(int j=0;j<NS;j++){s->x[j]*=.01;s->v[j]*=.01;}
  }
  if(s->mode!=3 || s->from==s->to)geometry(s,e[12]);
}
void perform(int count,int ne,const double*ev,const double*cfg,const double*body,
             float*pcm,float*vis,float*meas,float*loads){
  Wire strings[N]={0};
  for(int s=0;s<6;s++)init(strings+s,cfg+6*s);
  double q[NB]={0},u[NB]={0},ab[NB],f[6],bf[6],y[6]={0},v[6]={0};
  const double *kb=body,*db=kb+NB,*rad=db+NB,*hit=rad+NB,*b=hit+NB;
  int i=0;const double dt=1./FS;
  for(int t=0;t<count;t++){
    while(i<ne && ev[i*14]<=t){
      const double*e=ev+i*14;int s=e[1];
      arm(strings+s,e,i,t);
      meas[i*6]=-1;meas[i*6+1]=-1;meas[i*6+4]=-1;
      i++;
    }
    double slap=0,knock=0;
    for(int j=0;j<6;j++){
      Wire*s=strings+j;f[j]=0;
      int age=t-s->start;
      if(s->ev>=0){
        const double*e=ev+14*s->ev;
        float*m=meas+6*s->ev;
        if(s->mode==3 && age<=1200 && !(age%24)){
           double p=.5-.5*cos(PI*age/1200.);
           geometry(s,cfg[6*j+5]*exp(-log(2.)*(s->from+(s->to-s->from)*p)/12.));
        }
        if(e[13]>0 && age>=405 && age<488){
          double a=(age-405)/83.;
          slap+=e[13]*sin(PI*a)*sin(PI*a);
        }
        if(!s->off){
          double w=s->bl*v[j],z=s->bl*y[j];
          for(int n=0;n<NS;n++){w+=s->v[n]*s->pick[n];z+=s->x[n]*s->pick[n];}
          double contact=s->kp*fmax(0.,s->tip-z)*fmax(0.,fmin(1.75,1.+.14*(s->speed-w)));
          if(s->ramp)contact*=fmax(0.,1.-(double)s->ramp/s->fall);
          double ref=-.0028+age*dt*s->ctrl;
          double drive=2700*(ref-s->tip)+5.9*(s->ctrl-s->speed);
          s->speed+=(drive-contact)*dt/.005;
          s->tip+=s->speed*dt;
          if(contact>1e-8){
            if(m[0]<0)m[0]=t;
            m[1]=t;m[2]=fmax(m[2],contact);m[3]+=contact*dt;
          }
          f[j]=contact;
          /* Short nail/bridge load on damped attacks, derived from elastic force rate. */
          if(s->mode==1 || s->mode==2)
              knock+=3.2*(contact-s->feed);
          s->feed=contact;
          if(s->ramp==0 && s->tip>=s->edge){s->ramp=1;m[4]=t;m[5]=z;}
          else if(s->ramp>0 && ++s->ramp>s->fall)s->off=1;
          if(age>2050)s->off=1;
        }
      }
      double stop=(t>=s->nextmute?860.:0.)+(t>=s->mute?105.:0.);
      if(s->mode==1 || s->mode==2)stop+=age<426?115:470;
      double local=(s->partial>1 && age<3200)?900.:0.;
      double reaction=s->bl*f[j]-s->T/s->L*y[j];
      for(int n=0;n<NS;n++){
        double a=s->pick[n]*f[j]-s->k[n]*s->x[n]-(s->loss[n]+stop+local*s->node[n])*s->v[n];
        s->a[n]=a;reaction-=s->g[n]*a;
      }
      bf[j]=reaction;
      if(!(t%10))loads[t/10*6+j]=f[j];
    }
    double sound=0;
    for(int k=0;k<NB;k++){
      double acc=hit[k]*(slap+knock)-kb[k]*q[k]-db[k]*u[k];
      for(int j=0;j<6;j++)acc+=b[j*NB+k]*bf[j];
      ab[k]=acc;u[k]+=dt*acc;q[k]+=dt*u[k];sound+=rad[k]*acc;
    }
    pcm[t*2]=sound;
    /* Independent piezo-like bridge-load observation, kept separate from the body microphone. */
    pcm[t*2+1]=bf[0]+bf[1]+bf[2]+bf[3]+bf[4]+bf[5]+.12*slap+.49*knock;
    for(int j=0;j<6;j++){
      Wire*s=strings+j;
      double acc=0;
      for(int k=0;k<NB;k++)acc+=b[j*NB+k]*ab[k];
      v[j]+=dt*acc;y[j]+=dt*v[j];
      for(int n=0;n<NS;n++){
         s->v[n]+=dt*(s->a[n]-s->g[n]*acc);
         s->x[n]+=dt*s->v[n];
      }
      if(!(t%EXPORT)){
        float*tr=vis+(t/EXPORT*6+j)*(NS+2);
        tr[0]=s->L;tr[1]=y[j];
        for(int n=0;n<NS;n++)tr[2+n]=s->x[n]*s->inv;
      }
    }
  }
}
