"""Physical contact adapters for the percussion bench.

All geometry is in metres. Tips are the bottoms of the *unloaded* tools. A
downward command bends the shank, it cannot prescribe the solved head motion.
The engine owns the moving masses, contact test, reaction and radiation. The
fixed axes transform the Z-up stage (also the preview vertices) into the bench.
No event or collision is inferred from the marked regions in the viewer.
"""
import numpy as np
from . import library as lib, drums, plateset, skinset, wood, yangqin

KINDS = ('triangle', 'yangqin', *drums.KINDS, *skinset.KINDS, *plateset.KINDS,
         *wood.KINDS, 'maracas')
_FLAT = [[1,0,0],[0,1,0],[0,0,1]]
_FACE = [[1,0,0],[0,0,1],[0,-1,0]]  # stand the instrument on its back
_PAIR = [[0,1,0],[-1,0,0],[0,0,1]]
_SKIN = ('djembe','tom_tom','tanggu')
_PLATE = ('small_gong','suspended_cymbal','hi_hat')
_CLIP = np.clip


def _zone(x,y,w,h,label,z=0.):
    return dict(x=float(x),y=float(y),z=float(z),w=float(w),h=float(h),label=label)


def _spec(origin, home, tip, guide, zones, span, axes=_FLAT, tools=('mallet','mallet')):
    return dict(origin=list(origin),axes=axes,home=np.asarray(home).tolist(),
                tools=list(tools),radius=np.broadcast_to(tip,(2,)).tolist(),
                guide=guide,zones=zones,span=float(span))


def _circle_home(x, z=.024):
    return [[-x,0,z],[x,0,z]]


def _height(k,r):
    b=plateset.data(k)
    R,hole,gap=b['params'][:3]
    return gap/2 + np.interp(r,np.linspace(hole,R,33),b['profile'][0])


def _muyu(x,y):
    # Sphere support above the curved wooden lip. Same normal projection
    # as wood._mallet_rest, evaluated for many knots at once.
    a,c,h=.0685,.0625,.045
    d=.012*h
    for _ in range(9):
        X=x/(1.+d/a**2)
        Y=y/(1.+d/c**2)
        Z=h*np.sqrt(np.maximum(0.,1.-(X/a)**2-(Y/c)**2))
        d=.012/np.sqrt((X/a**2)**2+(Y/c**2)**2+(Z/h**2)**2)
    return Z*(1.+d/h**2)-.012


def _jaw(x,y):
    # Upper castanet, profile of the outer turned shell in tools/atelier.py.
    angle=np.arcsin(wood.BOX['castanets'][1]/.070)
    a,b=np.cos(angle),np.sin(angle)
    h=.015
    for _ in range(5):
        v=((y-.036-h*b)/a+.036)/.034
        r=np.hypot(v,x/(.029*np.maximum(.7,1.-.16*v)))
        h=np.interp(r,[0,.29,.51,.74,.88,.96,1],[.0158,.0151,.0142,.0119,.0086,.0056,.0029])
    return (h-b*(y-.036))/a, r


def _config(k):
    # Heights follow the root Xforms written by drums_usd, skinset_assets
    # and plateset_assets. Keep the actual stand and shell dimensions.
    if k in drums.KINDS or k in _SKIN:
        if k in drums.KINDS:
            R=float(drums.data(k)['radius'])
            H=.70 if k=='gong' else .83
            tip=drums.TIPS[k][-1]
        else:
            R=skinset.stock_radius(skinset.KINDS.index(k))
            H=dict(djembe=.6126,tom_tom=.84,tanggu=.514)[k]
            tip=skinset.TOOL[skinset.KINDS.index(k)][0]
        desc={'gong':'平心与锣肩高度不同','timpani':'踏板改变鼓膜张力',
              'snare':'踏板抬起时响弦贴膜','djembe':'踏板控制掌根制音',
              'tom_tom':'踏板控制背膜压入量','tanggu':'踏板控制背膜压入量'}[k]
        return _spec([0,0,H],_circle_home(min(.06,R*.33)),tip,'双手独立敲击，'+desc+'。',
                     [_zone(0,0,2*R,2*R,'击面')],max(.42,2.85*R),
                     _FACE if k=='gong' else _FLAT,
                     ('finger','finger') if k=='djembe' else ('mallet','mallet'))
    if k in _PLATE:
        R=float(plateset.data(k)['params'][0])
        x=R*(.32 if k=='small_gong' else .71)
        z=float(_height(k,x))
        tip=plateset.TIP[plateset.KINDS.index(k)]
        H=dict(small_gong=.23,suspended_cymbal=1.175,hi_hat=.866)[k]
        small=k=='small_gong'
        origin=[0,-z,H] if small else [0,0,H+z]
        guide='右槌击打曲面，'+('踏板闭合上下镲。' if k=='hi_hat' else '踏板控制接触阻尼。')
        return _spec(origin,_circle_home(x,.022),[.009,tip],guide,
                     [_zone(0,0,2*R,2*R,'锣面' if small else '镲面')],
                     2.85*R,_FACE if small else _FLAT,('finger','mallet'))
    if k=='clash_cymbals':
        gap=plateset.data(k)['params'][2]
        x=float(gap/2+plateset.data(k)['profile'][0,0]+.080)
        return _spec([0,0,.292],_circle_home(x,.020),.011,
                     '双手握住皮带，沿左右方向合拢再拉开。旋腕改变夹角。',
                     [_zone(s*x,0,.024,.07,n,.020) for s,n in [(-1,'左带'),(1,'右带')]],
                     .69,_PAIR,('finger','finger'))
    if k=='bass_drum':
        # At rest P=(0,u,.008) above a lever inclined at 15 degrees.
        a=np.radians(15.)
        y=.167*np.cos(a)-.008*np.sin(a)
        z=.167*np.sin(a)+.008*np.cos(a)
        return _spec([0,-.5439+y,.034+z],[[-.108,0,.022],[0,0,.022]],.013,
                     '用右指压下踏板，带动摆槌前转。踏板或手指均可驱动。',
                     [_zone(0,.132*np.cos(a)-y,.085,.255,'踏板')],.84,_FLAT,('finger','finger'))
    if k=='tambourine':
        return _spec([0,-.026,.206],[[-.134,0,.020],[.042,0,.022]],[.010,.017],
                     '左手握鼓框上下摇动，右手拍鼓面。',
                     [_zone(-.134,0,.021,.06,'鼓框'),_zone(0,0,.254,.254,'鼓面')],
                     .42,_FACE,('finger','finger'))
    if k=='maracas':
        return _spec([0,0,-.168],[[-.115,0,.023],[0,0,.020]],.012,
                     '右手已握柄，沿任意方向往复移动，让内部颗粒撞击壳壁。',
                     [_zone(0,0,.025,.025,'握柄',.02)],.52,_FLAT,('finger','finger'))
    if k=='triangle':
        nodes=lib._engine(k).modes(.18,192,.010,200e9,7850.,1.,1.)[0]
        zones=[]
        for i,j,label in [(0,58,'底边'),(73,116,'右边'),(140,192,'左边')]:
            a,b=[[float(nodes[n,0]),float(nodes[n,2]-.07),0.] for n in [i,j]]
            zones.append(dict(_zone((a[0]+b[0])/2,(a[1]+b[1])/2,
                                    abs(a[0]-b[0])+.01,abs(a[1]-b[1])+.01,label),a=a,b=b))
        return _spec([0,-.005,.07],[[-.039,.018,.024],[.018,-.07,.024]],[.009,.004],
                     '右槌击杆，左指压杆制音。中央空洞与开口可挥空。',
                     zones,.295,_FACE,('finger','mallet'))
    if k=='yangqin':
        zones=[]
        for j,(_,_,x,y,l,r,*_) in enumerate(yangqin.COURSE_SPEC):
            zones.append(_zone(x+(r-l)/2-.506,y,l+r,.009,'弦组 '+str(j+1)))
        # Both beaters start above the left span of course 23. Move the
        # sticks only. The native wire tension and geometry stay unchanged.
        bridge,row=yangqin.COURSE_SPEC[22,2:4]
        home=[[bridge-.506-offset,row,yangqin.TIP_REST] for offset in (.293,.047)]
        spec=_spec([.506,0,yangqin.PLANE],home,.0047,
                   '两支琴竹按位置接触复弦。越过琴码可切换振动弦段。',
                   zones,1.25)
        spec['tuning']='中央 Do（C4）在第 23 弦组左段，双竹起始距码分别为 293 和 47 毫米。'
        return spec
    if k=='cajon':
        return _spec([0,0,0],_circle_home(.066,.016),.016,
                     '右手敲前面板，踏板改变箱内响弦间隙。',
                     [_zone(0,0,.274,.434,'面板')],.62,_FACE,('finger','finger'))
    if k=='castanets':
        return _spec([0,0,float(_jaw(0,-.009)[0])],[[-.037,.018,.012],[0,-.009,.012]],.007,
                     '下片固定，右指按压上片，松开使两片分离。',
                     [_zone(0,0,.058,.068,'上片')],.165,_FLAT,('finger','finger'))
    if k=='muyu':
        return _spec([0,0,float(_muyu(.022,-.035))],[[-.061,0,.016],[.022,-.035,.016]],
                     [.008,.012],'右槌敲木唇，横移改变受击侧。',
                     [_zone(0,-.031,.091,.036,'木唇')],.26,_FLAT,('finger','mallet'))
    raise KeyError(k)


def _arc(nodes, points):
    """Closest centreline, including the two open endpoints."""
    a=nodes[:-1,(0,2)]
    d=nodes[1:,(0,2)]-a
    v=points[:,None,:2]+[0,.07]-a
    t=_CLIP(np.sum(d*v,2)/np.sum(d*d,1),0,1)
    e=v-t[:,:,None]*d
    rr=np.sum(e*e,axis=2)
    j=rr.argmin(axis=1)
    rows=np.arange(len(t))
    # Signed in-plane component along (-dz,dx), matching ringing.advance.
    signed=(e[rows,j,1]*d[j,0]-e[rows,j,0]*d[j,1])/np.hypot(d[j,0],d[j,1])
    return (j+t[rows,j])/len(d),np.sqrt(rr[rows,j]),signed


def _part(shift=(0,0,0),turn=0.,pivot=(0,0,0),axis=(0,0,1)):
    return dict(shift=list(shift),turn=float(turn),pivot=list(pivot),axis=list(axis))


def _peak(v):
    return float(np.max(abs(v)))


def _grip(offset,limit):
    # Compliant take-up in the translational coupling. This 10 µm numerical
    # tolerance is continuous at either edge, and prevents floating-point IK
    # roundoff from releasing a stationary bed of grains at initialization.
    return np.sign(offset)*_CLIP(np.abs(offset)-1.e-5,0,limit)


def _seat(offset,width):
    """Finite reach across a strap or a frame clamp transverse to its guide."""
    return _CLIP(2.-np.linalg.norm(offset,axis=-1)/width,0.,1.)


class Adapter:
    """Single instrument with persistent mechanical state and 2.4 kHz controls."""
    def __init__(self,kind):
        self.spec=_config(kind)
        self.kind=kind
        self.inst=lib.create(kind)
        self.home=np.asarray(self.spec['home'])
        self.radius=None
        if kind in _SKIN or kind=='tambourine':
            self.radius=skinset.stock_radius(skinset.KINDS.index(kind))
        # The two kernels sample periodic polar grids (floor reduction in
        # skinset.field and plateset.point). Keep the lifted angle so that
        # crossing atan2's branch cut does not sweep the full rim in 1 tick.
        # Widen only the angle representation of this private instance.
        self.polar=(1,4) if kind in _SKIN else (1,) if kind in (*_PLATE,'tambourine') else ()
        for col in self.polar:
            self.inst.core.low[col]=-1.e6
            self.inst.core.high[col]=1.e6

    def _controls(self,tips,roll,pedals):
        k=self.kind
        u=np.zeros((len(tips),len(self.inst.keys)))
        left,right=tips[:,0],tips[:,1]
        x,y,z=right.T
        p=pedals[:,0]
        if k in drums.KINDS:
            for j,a in enumerate((left,right)):
                u[:,3*j:3*j+2]=_CLIP(a[:,:2]-[.08*j-.04,0],-.48,.48)
                u[:,3*j+2]=_CLIP(drums.TIPS[k][0]-a[:,2],-.095,.095)
            u[:,6]=1.-p if k=='snare' else p
            u[:,7]=p if k=='gong' else pedals[:,1]
        elif k in _SKIN or k=='tambourine':
            tamb=k=='tambourine'
            gap=skinset.TOOL[skinset.KINDS.index(k)][4]
            for j,a in enumerate([right] if tamb else [left,right]):
                u[:,3*j]=np.minimum(np.hypot(a[:,0],a[:,1])/self.radius,1.3)
                u[:,3*j+1]=np.arctan2(a[:,1],a[:,0])
                # Hard travel stop of the stick drive, before a deeply
                # pressed tool could sweep unsupported across the membrane.
                u[:,3*j+2]=_CLIP(gap-a[:,2],-.065,gap+.012)
            u[:,-1]=_grip(self.home[0,2]-left[:,2],.054) if tamb else .006*p
            if tamb:u[:,-1]*=_seat(left[:,:2]-self.home[0,:2],.018)
        elif k=='bass_drum':
            # Invert the actual tread hinge. The native driver maps pedal arc
            # to a beater rotation using its 205 mm rod.
            y0=y+self.spec['origin'][1]+.5439
            z0=z+self.spec['origin'][2]-.034
            a=np.arctan2(z0,y0)-np.arcsin(.008/np.maximum(.008,np.hypot(y0,z0)))
            active=(abs(x)<.0425)&(y0>.02)&(y0<.264)
            u[:,0]=.095
            u[:,1]=np.maximum(.125*p,np.where(active,_CLIP((15-np.degrees(a))/113,0,.125),0.))
            u[:,2]=.006*pedals[:,1]
        elif k in _PLATE:
            R=plateset.data(k)['params'][0]
            r=np.hypot(x,y)
            u[:,0]=np.minimum(1.25,r/R)
            u[:,1]=np.arctan2(y,x)
            u[:,2]=_CLIP(plateset.GAP+_height(k,r)-_height(k,self.home[1,0])-z,
                         -.065,plateset.GAP+.012)
            if k=='hi_hat':u[:,3]=.021*p
            else:u[:,7]=p
            u[:,9]=dict(small_gong=.63,suspended_cymbal=.48,hi_hat=.65)[k]
        elif k=='clash_cymbals':
            u[:,3]=_CLIP(left[:,0]-self.home[0,0],-.02,.067)
            u[:,4]=_CLIP(self.home[1,0]-right[:,0],-.02,.067)
            u[:,5:7]=_CLIP(roll*[-1,1],-.1,.1)
            engaged=_seat(tips[:,:,1:]-self.home[:,1:],.025)
            u[:,3:5]*=engaged
            u[:,5:7]*=engaged
            u[:,8]=.11+.89*p
        elif k=='maracas':
            u[:]=_grip(right-self.home[1],.19)
        elif k=='triangle':
            core=self.inst.core
            u[:,1],r,side=_arc(core.nodes,right)
            u[:,4],s,_=_arc(core.nodes,left)
            # Distance from the beater centre to a rounded 5 mm steel rod.
            # Normal guide acts on the front hemisphere of the rod.
            h=np.maximum(.0005,z+.009)
            # Beyond tangency, the extra motion compresses the spring.
            # Keep orientation on the approach side of the steel, with a
            # 4 mm carriage stop. The handle cannot turn through the steel.
            u[:,0]=_CLIP(core.params[4]+.009-np.hypot(r,h),-.06,core.params[4]+.004)
            u[:,2]=np.arctan2(np.maximum(h,.009),-side)
            depth=.014-np.hypot(s,np.maximum(.0005,left[:,2]+.014))
            u[:,3]=_CLIP(3000*depth,0,12)
            u[:,5]=15.
            # Physical limit of the guide. Preserve the previous endpoint.
            if self.inst.end is not None:u[0,0]=self.inst.end[0]
            limit=5.99/lib.RATE
            if np.max(np.abs(np.diff(u[:,0])))>limit:
                for i in range(1,len(u)):
                    u[i,0]=min(u[i-1,0]+limit,max(u[i-1,0]-limit,u[i,0]))
        elif k=='yangqin':
            for j,a in enumerate([left,right]):
                u[:,4*j:4*j+3]=_CLIP(a+[.506,0,0],[-.1,-.4,-.022],[1.1,.4,.12])
                u[:,4*j+3]=.85
            u[:,8]=p*6.
        elif k in wood.KINDS:
            if k=='muyu':
                along=(-y-.013)/.036
                side=.5+x/.091
                travel=.016+_muyu(x,y)-self.spec['origin'][2]-z
                inside=(abs(x)<.0455)&(along>=0)&(along<=1)
                u[:,4]=1.-.95*p
            elif k=='cajon':
                along=.5+y/.434
                side=.5+x/.274
                inside=(abs(x)<.137)&(abs(y)<.217)
                travel=.016-z
                u[:,4]=.06+1.94*p
            else:
                h,r=_jaw(x,y)
                along=(.036-y)/.07
                side=.5+x/.058
                travel=(h-self.spec['origin'][2]-z)/np.maximum(along,.25)
                inside=(r<1)&(along>.20)
                u[:,4]=1.+p
            u[:,0]=np.where(inside,_CLIP(1000*travel,0,20 if k=='castanets' else 34),0.)
            u[:,1]=_CLIP(along,0,1)
            u[:,2]=_CLIP(side,0,1)
            u[:,3]=1.
        for col in self.polar:
            if self.inst.end is not None:
                u[0,col]=self.inst.end[col]
            u[:,col]=np.unwrap(u[:,col])
        return u

    def advance(self,tips,roll,pedals):
        tips,roll,pedals=(np.asarray(a,dtype=float) for a in (tips,roll,pedals))
        n=len(tips)
        if (n<2 or tips.shape!=(n,2,3) or roll.shape!=(n,2) or pedals.shape!=(n,3)
                or not all(np.isfinite(a).all() for a in (tips,roll,pedals))):
            raise ValueError("Expected finite position, roll and pedal trajectories")
        u=self._controls(tips,roll,_CLIP(pedals,0.,1.))
        r=self.inst.advance(u)
        k=self.kind
        end=tips[-1].copy()
        f=[0.,0.]
        hit=None
        parts={}
        detail='接触峰值'
        if k in drums.KINDS:
            f=r['impact_N'].max(0).tolist()
            end[:]=r['tip_m'][-1]
            end[:,2]=drums.TIPS[k][0]-end[:,2]
            detail='双槌接触力'
        elif k in _SKIN or k=='tambourine':
            gap=skinset.TOOL[skinset.KINDS.index(k)][4]
            if k=='tambourine':
                f=[_peak(r['reaction'][:,3]),_peak(r['impact_N'][:,0])]
                hit=f[1]>0 or bool(np.any(r['stop_hits']+r['disc_hits']))
                dz=-float(r['shell_drop_m'][-1])
                if _seat(end[0,:2]-self.home[0,:2],.018)>0.:
                    end[0]=self.home[0]+[0.,0.,dz]
                end[1,2]=gap-r['tip_m'][-1,0]
                parts['Rig/Carriage']=_part([0.,0.,dz])
                detail='左手框架反力 · 右手击膜力'
            else:
                f=r['impact_N'].max(0).tolist()
                end[:,2]=gap-r['tip_m'][-1]
                detail='双手击膜力'
        elif k=='bass_drum':
            arc=float(u[-1,1])
            f[1]=_peak(r['impact_N'][:,0])
            pivot=np.array([0,-.5439,.034])-self.spec['origin']
            parts['Tread']=_part(turn=-np.radians(113*arc),pivot=pivot,axis=[1,0,0])
            pivot2=np.array([0,-.2159-.021,.3484+.2794*.095-.205*np.cos(.38)])-self.spec['origin']
            parts['Rig/Kick']=_part(turn=-r['beater_rad'][-1],pivot=pivot2,axis=[1,0,0])
            if abs(end[1,0])<.0425 and .02<end[1,1]-pivot[1]<.264:
                a=np.radians(15-113*arc)
                end[1,2]=max(end[1,2],pivot[2]+(.008+(end[1,1]-pivot[1])*np.sin(a))/np.cos(a))
            detail='踏板摆槌击膜力'
        elif k in _PLATE:
            f[1]=_peak(r['stick_N'])
            end[1,2]=plateset.GAP-r['tip_m'][-1]+_height(k,np.hypot(*end[1,:2]))-_height(k,self.home[1,0])
            hit=bool(f[1]>0. or _peak(r['rim_N'])>0.)
            if k=='hi_hat':
                for i,path in enumerate(('Body/Front','Body/Back')):
                    parts[path]=_part([0.,0.,float((2*i-1)*r['drop_m'][-1,i])])
            detail='槌头接触力'
        elif k=='clash_cymbals':
            f=[_peak(r['rim_N'])]*2
            for i,path in enumerate(('Body/Front','Body/Back')):
                s=1-2*i
                pivot=np.array([-.039*s,0,.02])
                dx=float(s*r['drop_m'][-1,i])
                a=float(s*r['tilt_rad'][-1,i])
                parts[path]=_part([dx,0.,0.],a,pivot)
                dr=self.home[i,0]-pivot[0]
                if _seat(end[i,1:]-self.home[i,1:],.025)>0.:
                    end[i]=[pivot[0]+dx+dr*np.cos(a),dr*np.sin(a),.02]
            detail='两片镲缘合力'
        elif k=='maracas':
            f[1]=float(np.linalg.norm(r['reaction'],axis=1).max())
            count=int(r['wall_hits'].sum())
            hit=count>0
            detail=f'撞壁 {count} 次 · 握柄反力'
            shift=r['vessel_m'][-1].tolist()
            end[1]=self.home[1]+shift
            parts['Vessel']=parts['Grains']=_part(shift)
        elif k=='triangle':
            f=[_peak(u[:,3]),_peak(r['peak_n'])]
            hit=f[1]>0
            # Project the solved radial guide displacement onto the normal.
            # In open space the hand travels freely beyond the native guide.
            q=self.inst.core.curve(u[-1,1])
            centre=np.array([q[0],q[2]-.07,-.009])
            v=end[1]-centre
            v[2]=max(.0005,v[2])
            dist=np.linalg.norm(v)
            if dist<.093:
                end[1]=centre+v*((.033-r['tip_m'][-1])/dist)
            if u[-1,3]>0.:
                end[0,2]=max(0.,end[0,2])
            detail='左指夹持 · 右槌接触力'
        elif k=='yangqin':
            f=r['reaction'].max(0).tolist()
            end[:,2]=r['tip_m'][-1]
            detail='双竹击弦力'
        elif k in wood.KINDS:
            f[1]=_peak(r['reaction'])
            if k=='castanets':
                angle=np.arcsin(.010/.070)-np.arcsin(_CLIP((.01-r['travel_m'][-1])/.07,0,.99))
                pivot=[0,.036,-self.spec['origin'][2]]
                parts['Upper']=_part(turn=angle,pivot=pivot,axis=[1,0,0])
                height,rr=_jaw(*end[1,:2])
                if rr<1.:
                    end[1,2]=max(end[1,2],height-self.spec['origin'][2]+(end[1,1]-.036)*np.sin(angle))
                detail='木壳闭合力'
            elif u[-1,0]>0:
                lip=0 if k=='cajon' else _muyu(*end[1,:2])-self.spec['origin'][2]
                end[1,2]=lip+.016-r['travel_m'][-1]
        if hit is None:hit=max(f)>0.
        active=[]
        if hit:
            if k=='yangqin':
                active=np.flatnonzero(np.max(r['contact_N'],axis=0)>0.).tolist()
            elif k=='clash_cymbals':
                active=[0,1]
            elif k=='triangle':
                arcs=u[:-1,1][r['peak_n']>0]
                active=np.unique(np.searchsorted([.34,.67],arcs)).tolist()
            elif k=='tambourine':
                active=([0] if np.any(r['stop_hits']+r['disc_hits']) else [])+([1] if f[1] else [])
            else:
                active=[0]
        status=dict(force=f,hit=bool(hit),detail=detail,active=active,renderTips=end.tolist(),parts=parts)
        return r['audio'],status


def probe(kind):
    """Test input in metres, independent of any instrument example or score."""
    left,right=np.array(_config(kind)['home'])
    a,b=left.copy(),right.copy()
    duration=.036
    if kind=='maracas':
        b[0]+=.067
    elif kind=='clash_cymbals':
        a[0]+=.045
        b[0]-=.045
        duration=.091
    elif kind=='bass_drum':
        b[2]=-.037
        duration=.070
    else:
        b[2]=-.008
    return [(.064,left.tolist(),right.tolist()),(duration,a.tolist(),b.tolist()),
            (.010,a.tolist(),b.tolist()),(duration,left.tolist(),right.tolist()),
            (.056,left.tolist(),right.tolist())]

