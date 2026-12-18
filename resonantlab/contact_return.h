/* One frozen-geometry, backward-Euler contact return. The three components
 * share the exact impulse-to-relative-velocity map of continuum.c.
 * Normal and the two tangent rows are solved by a Schur complement.
 * Used inside contact() during the implicit build. */
    double vt=nz*vy-ny*vz-spin;
    double kt=.69*a->K,ct=.65*a->C+dt*kt;
    double Im=a->inverse_mass, Ia=A/s->axmass, Ir=A*s->torsion_invm;
    double M[3][3];
    for(int jcol=0;jcol<3;jcol++) {
        double yy0=jcol==0?gy:jcol==1?nz:0.;
        double zz0=jcol==0?gz:jcol==1?-ny:0.;
        double ax=jcol==0?ridge:jcol==1?0.:1.;
        double rot=jcol==0?-dr:jcol==1?1.:0.;
        /* The following push/pull and tilt terms reproduce the live
         * geometry, including axial texture on helically wound strings. */
        double pl=ax-sy*yy0-sz*zz0;
        double uy=(I+Im)*(yy0+ax*sy)-Im*sy*pl;
        double uz=(I+Im)*(zz0+ax*sz)-Im*sz*pl;
        double ux=Ia*ax+Im*pl;
        M[0][jcol]=gy*uy+gz*uz+ridge*ux-dr*Ir*rot;
        M[1][jcol]=nz*uy-ny*uz+Ir*rot;
        M[2][jcol]=ux;
    }
    double D=1.+dt*c*M[0][0];
    double f0=(a->K*(R-r)+c*normal)/D;
    double qy=dt*c*M[0][1]/D,qx=dt*c*M[0][2]/D;
    double By=kt*s->fy[m]+ct*(vt-dt*M[1][0]*f0);
    double Bx=kt*s->fx[m]+ct*(vx-dt*M[2][0]*f0);
    double Cyy=dt*ct*(M[1][1]-M[1][0]*qy);
    double Cyx=dt*ct*(M[1][2]-M[1][0]*qx);
    double Cxy=dt*ct*(M[2][1]-M[2][0]*qy);
    double Cxx=dt*ct*(M[2][2]-M[2][0]*qx);
    double f=0.,ft=0.,fx=0.,uy=vt,ux=vx;
    int plastic=0;
    if(f0>0.) {
        double lo=0.,hi=1.;
        for(int pass=0;pass<=39;pass++) {
            double a0=pass==0?1.:(pass==39?lo:.5*(lo+hi));
            double e=1.+a0*Cyy,h=1.+a0*Cxx;
            double ratio=a0/(e*h-a0*a0*Cyx*Cxy);
            ft=ratio*(h*By-a0*Cyx*Bx);
            fx=ratio*(e*Bx-a0*Cxy*By);
            f=f0-qy*ft-qx*fx;
            uy=vt-dt*(M[1][0]*f+M[1][1]*ft+M[1][2]*fx);
            ux=vx-dt*(M[2][0]*f+M[2][1]*ft+M[2][2]*fx);
            double bound=a->mu*f*(.76+.24/(1.+(ux*ux+uy*uy)/.0025));
            if(f<=0.||ft*ft+fx*fx>bound*bound) {
                hi=a0;
                plastic=1;
            } else if(!pass)break;
            else lo=a0;
        }
    }
    if(plastic)s->slipping+=dt;
    else if(f>0.)s->sticking+=dt;
    if(f>0.) {
        s->fy[m]+=dt*(ft-kt*s->fy[m])/ct;
        s->fx[m]+=dt*(fx-kt*s->fx[m])/ct;
    } else s->fy[m]=s->fx[m]=0.;
