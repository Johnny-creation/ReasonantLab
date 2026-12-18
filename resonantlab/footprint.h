/* Tangent-plane micro-foundation on a helically wound wire.
 * The contact potential at fixed phase gradient is
 * K/2 * sum w_i [gap + rib cos(phase + k*x_i) - x_i^2/(2*radius)]_+^2.
 * Integrate the normal and the azimuth/axial derivatives together.
 * The inverse-mass return in contact_return.h uses the resultant wrench.
 * No reference to target pitch, speed-to-gain law or sound profile. */
{
    double gap=R-r, F=0.,dphiF=0.,active=0.;
    double sn=sin(phase),cs=cos(phase);
    /* Resolve a fixed physical footprint. Existing contact law is the
       stiffness of the whole tip. Trapezoidal samples share that stiffness. */
    /* Enforce at least 4.8 quadrature intervals per winding period.
       The minimum keeps equal weights on the two bass wires in this study. */
    int Q=(int)fmax(12.,ceil(4.8*micro_width/s->pitch));
    double da=k*micro_width/Q;
    double ca=cos(da),sa=sin(da),c0=1.,s0=0.;
    for(int i=0;i<=Q;++i){
        double x=i*(micro_width/Q);
        double delta=gap-.5*x*x/a->rad;
        double gain=(i==Q?.5:1.)/(2.*Q);
        double plus=fmax(0.,delta+s->rib*(cs*c0-sn*s0));
        double minus=i?fmax(0.,delta+s->rib*(cs*c0+sn*s0)):0.;
        F+=gain*(plus+minus);
        active+=gain*((plus>0.)+(minus>0.));
        dphiF-=gain*((plus+minus)*sn*c0+(plus-minus)*cs*s0);
        double c1=c0*ca-s0*sa;
        s0=s0*ca+c0*sa;c0=c1;
    }
    if(!(active>0.)){s->fy[m]=s->fx[m]=0.;return 0.;}
    R=r+F/active;
    ridge=s->rib*k*dphiF/F;
    local_tip.K*=active;
    local_tip.C*=active;
}
