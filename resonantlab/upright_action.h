/* Included by piano.c only for the vertical action.
 * Position h runs horizontally from the full-blow rail toward the wires.
 * The butt return spring is preload plus stiffness. A bridle pulls back
 * during key return. There is no repetition lever or vertical gravity term.
 * Coordinates referred to hammer nose and front of key. */
static double action_step(Piano *p, Action *a, double goal, double soft,
                          double *trace, double *reaction) {
    double dt=p->dt;
    a->tip += clamp(goal-a->tip,-1.8*dt,1.5*dt);
    double x=a->key,v=a->key_v,h=a->hammer,vh=a->hammer_v;
    double finger=a->tip>x?fmax(0.,32000.*(a->tip-x)-5.*v):0.;
    *reaction+=finger;
    double height=p->ratio*x,rail=.0175*soft;
    if (!a->escaped && height>=p->blow-p->escape) {
        a->escaped=1;a->flight=0.;a->touched=0;
    }
    if (x<.0067) a->captured=0;
    if (a->escaped && x<.0025 && height<=h+.0001) a->escaped=0;
    if (a->escaped && x<=0. && h<.00015) a->escaped=0;
    double push=0.;
    if(!a->escaped && height>=h)
        push=fmax(0.,14600.*(height-h)+12.*(v*p->ratio-vh));
    double load=0.;
    if (h>p->blow-.009){
        load=felt(p,a,p->practice);
        if (load>0.&&!a->touched) {
            trace[IMPACT*KEYS]=vh;trace[FLIGHT*KEYS]=a->flight;a->touched=1;
        }
    }
    if (a->escaped && !a->touched) a->flight+=dt;
    trace[FELT*KEYS]+=load;trace[JACK*KEYS]+=push;
    double bed=(x>p->dip)?fmax(0.,87000.*(x-p->dip)+85.*v):0.;
    double preload=.248+8.*x;
    if (a->damped && x>.004 && a->damper<.004) preload+=.085;
    double slack=.020+3.4*x;
    double bridle=(h>slack)?fmax(0.,18.*(h-slack)+.085*(vh-3.4*v)):0.;
    double back=(h<rail)?fmax(0.,4430.*(rail-h)-8.7*vh):0.;
    double spring=.033+1.27*h+.019*vh;
    a->key_v+=dt*(finger-bed-preload-1.45*v-p->ratio*push+3.4*bridle)/.059;
    a->key+=dt*a->key_v;
    if (a->key<=0.) a->key=a->key_v=0.;
    double check=p->blow-.016;
    if (a->captured) {
        a->hammer=check;a->hammer_v=0.;
    } else {
        a->hammer_v+=dt*(push+back-load-bridle-spring)/a->mass;
        a->hammer+=dt*a->hammer_v;
        if (a->escaped && x>.0072 && vh<0. && h>=check && a->hammer<=check) {
            a->captured=1;a->hammer=check;a->hammer_v=0.;
        }
        if (a->hammer<=0.) a->hammer=a->hammer_v=0.;
    }
    return load;
}
