/* Optional solver-rate instrumentation for the acoustic guitar bench.
 * One independent, identical passive body per saddle in the diagonal arm.
 * This preserves driving-point dynamics and eliminates cross-port paths.
 * No direct plate taps in that ablation. */
// Output order at the beginning of a sample: normal(6), tool reaction(3),
// tip position(3), clamp reaction(3). Wire and bridge velocities are
// staggered, immediately after the kick.
enum { LAB_FIELDS=33 };
#define RL_PORT(g,j) ((g)->diagonal && (j)>0 ? &(g)->other[(j)-1] : &(g)->body)
void lab_probe(Guitar*g,float*data){g->probe=data;}
void lab_setup(Guitar*g,int diagonal,int drive_only){
    g->drive_only=drive_only;g->diagonal=diagonal;
    for(int j=0;j<5;j++)g->other[j]=g->body;
}
static double lab_advance(Guitar*g,double *loads,const double *forces,const double *v,float *out){
    double pressure=0.;
    if(!g->diagonal){
        body_step(&g->body,loads);
        pressure=body_audio(&g->body);
    }else{
        double local[22]={0};
        for(int j=0;j<6;j++){
            local[j]=loads[j];
            body_step(RL_PORT(g,j),local);
            pressure+=body_audio(RL_PORT(g,j));
            local[j]=0.;
        }
    }
    if(out){
        for(int k=0;k<3;k++){
            out[6+k]=forces[k];
            out[12+k]=(g->drive_only?0.:forces[k])-(g->pick.v[k]-v[k])*g->pick.m/dt;
        }
        for(int j=0;j<6;j++){
            const Wire *w=g->w+j;
            const double x=.447*L;
            int i=w->n*447/1000;
            while(i && w->x[i]>x)i--;
            while(i<w->n-1 && w->x[i+1]<x)i++;
            double h=(x-w->x[i])*w->ih[i+1];
            out[15+j]=(1-h)*w->v[i].y+h*w->v[i+1].y;
            out[21+j]=(1-h)*w->v[i].z+h*w->v[i+1].z;
            out[27+j]=body_vel(RL_PORT(g,j),j);
        }
    }
    return pressure;
}
/* Virtual impulse probe on the isolated body, unit N input, m/s output. */
void lab_ir(Guitar*g,int slot,int steps,double *out){
    double forces[22]={0};
    for(int i=0;i<steps;i++){
        forces[slot]=i==0?1.:0.;
        lab_advance(g,forces,NULL,NULL,NULL);
        for(int j=0;j<6;j++)*out++=body_vel(RL_PORT(g,j),j);
    }
}
