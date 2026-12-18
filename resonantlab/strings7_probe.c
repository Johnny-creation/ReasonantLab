/* Read-only projection of existing string states. No independent oscillator. */
#include "erhu.c"
void string_fields(const State *s,int number,double *out){
    for(int j=0;j<number;j++) {
        const String *p=&s->str[j];
        const Line *lines[3]={&p->y,&p->z,&p->twist};
        for(int d=0;d<3;d++)for(int point=0;point<=64;point++){
            const Line *l=lines[d];
            double x=(double)l->n*point/64.;
            int i=(int)x;
            *out++=(i==l->n)?l->q[i]:l->q[i]+(x-i)*(l->q[i+1]-l->q[i]);
        }
    }
}
void plate_fields(const void *p,int n,double *out){
    if(n==2)memcpy(out,((const Erhu*)p)->q,sizeof(double)*ER_MODES);
    else memcpy(out,((const State*)p)->q,sizeof(double)*M);
}
