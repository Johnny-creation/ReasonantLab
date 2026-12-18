/* Separate two-dimensional dry friction on crown/wood. The support is
   stationary. It can carry part of the shear that otherwise reaches the wire.
   Project a backward-Euler trial traction onto the Coulomb disk. */
if(s->floor_mu>0.){
    double len_x=sqrt(1.+dx*dx),invn=1./len_x,norm=sqrt(1.+dx*dx+dy*dy);
    double k=1710.,alpha=k*dt+.17;
    double ex=-dy*dx*invn/norm,ey=len_x/norm,ez=-dy*invn/norm;
    double vx=(speed[0]-dx*speed[2])*invn, vy=speed[0]*ex+speed[1]*ey+speed[2]*ez;
    double fx=(k*s->shear[i][0]+alpha*vx)/(1.+alpha*dt*inv);
    double fy=(k*s->shear[i][1]+alpha*vy)/(1.+alpha*dt*inv);
    double limit=s->floor_mu*floorN*norm;
    double ratio=fmin(1.,limit/fmax(1.e-15,hypot(fx,fy)));
    fx*=ratio;fy*=ratio;
    s->shear[i][0]+=dt*(fx-k*s->shear[i][0])/alpha;
    s->shear[i][1]+=dt*(fy-k*s->shear[i][1])/alpha;
    double traction[3]={-fx*invn-fy*ex,-fy*ey,dx*fx*invn-fy*ez};
    for(int d=0;d<3;++d){
        double dv=dt*inv*traction[d];
        speed[d]+=dv;s->free_v[i][d]+=dv;
        if(s->floor_trace)s->floor_trace[3*i+d]+=traction[d]/SUB;
    }
}

