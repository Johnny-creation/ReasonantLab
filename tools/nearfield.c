/* Pressure probes for the fixed 175-coordinate fan-braced shell.
 * Retarded physical surface quadrature. No microphone file input. */
#include "../resonantlab/bridgefit.c"

enum { NF_NX=44, NF_NY=36, NF_SIZE=4*NF_NX*NF_NY };

/* Geometry follows spatial_body.h::sb_panel, with Z pointing OUTWARDS in
 * the coordinate table. Shapes still denote inward normal motion. */
int nearfield_mesh(double *xyz,double *shape) {
    int n=0;
    double hole_area=0.;
    memset(shape,0,sizeof(double)*SB_N*NF_SIZE);
    for(int s=1;s<=4;s++) {
        int side=s>=3;
        for(int ix=0;ix<NF_NX;ix++){
            double u=(ix+.5)/NF_NX, x=.49347*u-.205;
            double half=body_halfwidth(x),depth=body_depth(x);
            double dx=.49347/NF_NX;
            double ds=side?hypot(dx,body_halfwidth(x+.5*dx)-body_halfwidth(x-.5*dx)):dx;
            double da=ds*(side?depth:2*half)/NF_NY;
            for(int iy=0;iy<NF_NY;iy++,n++){
                double v=(iy+.5)/NF_NY;
                double y=side?(s==3?half:-half):(2*v-1.)*half;
                xyz[3*n]=x;
                xyz[3*n+1]=y;
                xyz[3*n+2]=s==1?0.:s==2?-depth:-v*depth;
                if(s==1 && (x-.132)*(x-.132)+y*y < .0495*.0495) {
                    shape[n*SB_N+SB_AIR]=da;
                    hole_area+=da;
                    continue;
                }
                int k=sb_base(s);
                for(int i=1;i<=sb_rows(s);i++) for(int j=1;j<=sb_cols(s);j++)
                    shape[n*SB_N+k++]=da*sin(pi*i*u)*sin(pi*j*v);
            }
        }
    }
    for(int j=0;j<n;j++)
        shape[j*SB_N+SB_AIR]*=pi*.0495*.0495/hole_area;
    return n;
}

/* Independent forward integrator for a one-time, 1 N, one-step applied
 * force. Keep the two accelerometer point masses while measuring.
 * The free update has velocity increment dv. For D = M + h C/2 use
 * (D + P m_s P')^-1 D dv by a rank-two Woodbury correction. */
void nearfield_impulse(const double *p,int site,int samples,double sensor_kg,double *out) {
    Body b;
    body_init(&b,dt);
    apply_body(&b,p);
    double h[2][SB_TOP],w[2][SB_TOP];
    double gram[2][2]={{1.,0.},{0.,1.}};
    for(int j=0;j<2;j++) for(int n=0;n<SB_TOP;n++) {
        h[j][n]=.5*(b.ports[4*j].w[n]+b.ports[4*j+1].w[n]);
        w[j][n]=sensor_kg*b.impulse[n]*h[j][n]/dt;
    }
    for(int i=0;i<2;i++) for(int j=0;j<2;j++) for(int n=0;n<SB_TOP;n++)
        gram[i][j]+=h[i][n]*w[j][n];
    double det=gram[0][0]*gram[1][1]-gram[0][1]*gram[1][0];
    double loads[SB_PORTS]={0};
    for(int step=0;step<samples;step++,out+=SB_N) {
        double old[SB_N];
        memcpy(old,b.vel,sizeof(old));
        loads[2*site]=loads[2*site+1]=step==0?.5:0.;
        body_step(&b,loads);
        double a=0.,c=0.;
        for(int n=0;n<SB_TOP;n++){
            a+=h[0][n]*(b.vel[n]-old[n]);
            c+=h[1][n]*(b.vel[n]-old[n]);
        }
        double alpha=(a*gram[1][1]-c*gram[0][1])/det;
        double beta=(c*gram[0][0]-a*gram[1][0])/det;
        for(int n=0;n<SB_TOP;n++) {
            double correction=w[0][n]*alpha+w[1][n]*beta;
            b.vel[n]-=correction;
            b.q[n]-=dt*correction;
        }
        for(int n=0;n<SB_N;n++) out[n]=(b.vel[n]-old[n])/dt;
    }
}
