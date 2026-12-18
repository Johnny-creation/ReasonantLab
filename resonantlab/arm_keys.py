"""Two metric tool tips driving keys, bars and bell banks through Instrument.advance.

All coordinates are metres. Tip = lowest point of the unloaded tool. Under load
renderTips gives the resolved points instead. World-to-work is
(world - origin) @ axes.T. Note labels are metadata and never enter the engine.
"""
from __future__ import annotations

import numpy as np

from . import barsbank, chimes, earlykeys, library as lib
from .barsbank_native import native

_PIANOS = ('grand_piano', 'upright_piano')
_KEYS = _PIANOS + earlykeys.KINDS
_BARS = ('marimba',) + barsbank.KINDS
KINDS = _KEYS + _BARS + chimes.KINDS
_NAMES = ('C', 'C♯', 'D', 'E♭', 'E', 'F', 'F♯', 'G', 'A♭', 'A', 'B♭', 'B')
_LOW = dict(grand_piano=21, upright_piano=21, harpsichord=36, clavichord=36,
            marimba=45, xylophone=65, glockenspiel=72, vibraphone=53)


def _name(kind, idx):
    if kind not in _LOW:
        return {'tubular_bell':'管', 'bianzhong':'钟', 'kalimba':'簧舌'}[kind] + str(idx + 1)
    n = _LOW[kind] + idx
    return _NAMES[n % 12] + str(n // 12 - 1)


def _homes(kind, centers, lift):
    """Choose playable locations without retuning, crossing or parking off a key.

    Right C4, left C3 by nominal key name where possible. The two bar banks
    starting above middle C use their lowest two natural bars. Keep both heads
    on the bar while separating the carriages by at least 55 mm. Bell and tine
    labels refer to measured branches, not equal-tempered tuning targets.
    """
    if kind in _KEYS or kind in ('marimba','vibraphone'):
        left, right = max(0,48-_LOW[kind]), 60-_LOW[kind]
    else:
        left,right = {'xylophone':(0,2), 'glockenspiel':(0,2), 'tubular_bell':(6,11),
                      'bianzhong':(0,1), 'kalimba':(0,6)}[kind]
    home = centers[[left,right]].copy()
    outward = max(0., .056-(home[1,0]-home[0,0]))/2
    home[:,0] += [-outward,outward]
    home[:,2] += lift
    tuning = f'右 {_name(kind,right)} · 左 {_name(kind,left)}'
    if kind == 'clavichord':
        tuning += '（A4=415 Hz）'
    elif kind in ('xylophone','glockenspiel'):
        tuning += '（低端相邻自然音）'
    elif kind == 'tubular_bell':
        tuning = '右 管12 约196 Hz · 左 管7 约128 Hz（第一弯曲分音）'
    elif kind == 'bianzhong':
        tuning = '右 钟2 约395 Hz · 左 钟1 约373 Hz（正面音）'
    elif kind == 'kalimba':
        tuning = '右 簧舌7 约429 Hz · 左 簧舌1 约469 Hz（双臂间距受限）'
    return home,tuning


class _TwinChimes(chimes.Chart):
    """Two finite-inertia tips, one shared bank. Kalimba uses one shared box."""
    def __init__(self, kind):
        super().__init__(kind)
        self.lib = native('arm_keys')
        self.state = np.zeros(2*self.n + 4)

    def observe(self):
        return dict(q=self.state[:self.n].copy(), v=self.state[self.n:2*self.n].copy(),
                    tip_m=self.state[-4::2].copy(), tip_m_s=self.state[-3::2].copy())

    def advance(self, ctrl):
        u = np.ascontiguousarray(ctrl, float)
        if u.shape[1] != 8:
            raise ValueError('two four-channel contact charts required')
        audio = np.empty((len(u)-1)*20)
        z = np.empty((len(u)-1, 12+2*self.n))
        rc = self.lib.step(len(z), *(a.ctypes.data for a in
                                   (u, *self.arrays, self.state, audio, z)))
        if rc:
            raise FloatingPointError('bell contact exceeded energy or travel limits')
        return dict(audio=audio, reaction=z[:, :2], impact_N=z[:, 2:4], tip_m=z[:, 4:6],
                    tip_m_s=z[:, 6:8], contact_index=z[:, 8:10].astype(int), impulse_Ns=z[:, 10:12],
                    vibration=z[:, 12:12+self.n], modal_velocity=z[:, 12+self.n:])


def _instrument(kind):
    ins = lib.create(kind)
    profile = 'library'
    if kind in chimes.KINDS:
        ins.core = _TwinChimes(kind)
        ins.keys = tuple(f'{side}_{p}' for side in ('left','right')
                         for p in ('rack_m','span_fraction','drop_m','clearance_m'))
        profile = 'dual'
    elif kind == 'grand_piano' or kind in barsbank.KINDS:
        try:
            if kind == 'grand_piano':
                from .arm_grand import piano as engine
                profile = 'concert_224'
            else:
                from .arm_bells import barsbank as engine
                profile = 'steel_440' if kind == 'glockenspiel' else 'library'
        except ModuleNotFoundError as e:
            if e.name not in {__package__+'.arm_grand', __package__+'.arm_bells'}:
                raise
            return ins, 'library'
        if tuple(engine.controls(kind)) != ins.keys:
            raise ValueError('incompatible arm instrument schema')
        kw = {'substeps':2} if kind in ('xylophone','vibraphone') else {}
        ins.core = engine.create(kind,**kw)
    return ins, profile


def _key_geometry(kind):
    # Exact front and relieved rear pads from piano_usd, upright_build, earlykeys_build.
    if kind in _PIANOS:
        black = np.isin((np.arange(88)+9)%12, (1,3,6,8,10))
        x = (np.cumsum(~black)-26-.5*(~black))*.0235
        if kind == 'grand_piano':
            white, sharp = (.0465,.7415,.0226,.055), (.139,.7555,.0125,.126)
            rear = (.138,.128,.0096)
            fulcrum, pivot, arm = .26, .724, .237
        else:
            white, sharp = (.045,.742,.0225,.075), (.132,.759,.01145,.097)
            rear = (.134,.104,.01147)
            fulcrum, pivot, arm = .207, .728, .195
        f = np.full(len(x), fulcrum)
        arms = np.full(len(x), arm)
    else:
        keys = earlykeys.design(kind)['keys']
        black = np.array([not k['white'] for k in keys])
        x = np.array([k['key_x'] for k in keys])
        pivot = .038 if kind == 'clavichord' else .047
        f = np.array([k['fulcrum_y'] for k in keys])
        arms = f - np.array([k['finger_y'] for k in keys])
        white, sharp = (.033,pivot+.013,.022,.052), (.084,pivot+.030,.010,.040)
        rear = (.0815,.045,.011)
    dimensions = np.where(black[:,None], sharp, white)
    center = np.c_[x, dimensions[:,:2]]
    origin = np.array([(x[0]+x[-1])/2, white[0], white[1]])
    pads = np.c_[np.arange(len(x)), center-origin, dimensions[:,2:]].tolist()
    for i in np.flatnonzero(~black):
        a = b = rear[2]/2
        if kind == 'grand_piano':
            if not i or not black[i-1]: a = .0113
            if i+1==len(x) or not black[i+1]: b = .0113
        pads.append([i, x[i]-origin[0]+(b-a)/2, rear[0]-origin[1], 0., a+b, rear[1]])
    return origin, center-origin, dimensions[:,2:], np.array(pads), f-origin[1], pivot-origin[2], arms


class Adapter:
    def __init__(self, kind):
        if kind not in KINDS:
            raise ValueError(kind)
        self.kind = kind
        self.inst, profile = _instrument(kind)
        axes = np.eye(3)
        core = self.inst.core
        tool = 'mallet'
        radius = .0045
        lift = .022
        if kind in _KEYS:
            origin, centers, size, self.pads, self.f, pivot, self.arm = _key_geometry(kind)
            tool = 'finger'
            lift = .012
            guide = '前排按白键，后排按升降键。下键速度决定起音，抬起后可复奏。'
            if kind == 'harpsichord':
                guide = '缓慢下压可观察拨子挠曲，越过弦后发声，松键复位。'
            if kind == 'clavichord':
                guide = '按住后小幅改变深度可改变弦张力，松键止音。'
            if kind in earlykeys.KINDS:
                self.ratios = np.array([k["ratio"] for k in core.data["keys"]])
        elif kind in _BARS:
            if kind == 'marimba':
                b = core._data
                pos = np.c_[b['x'], b['y'], b['z']]
                radius = .0165
                self.last_velocity = np.zeros((2,3))
            else:
                b = core.b
                pos = b['origin']
                radius = barsbank.TIPS[barsbank.KINDS.index(kind)][0]
                self.rest = float(pos[:,2].max()+.047)
            origin = np.array([0., 0., pos[:,2].min()])
            centers = pos-origin
            size = np.c_[b['width'], b['length']]
            guide = '先升高再跨排，快速敲击后回提。沿音条长轴移动可改变泛音。'
        else:
            b = core.b
            self.gap, radius = chimes.TOOL[kind][0], chimes.TOOL[kind][6]
            if kind == 'kalimba':
                origin = np.array([0., .001, .0415])
                tool, lift = 'pick', .010
                centers = b['origin'].copy() - origin
                centers[:,1] -= .86*b['dims'][:,0]
                centers[:,2] = 0.
                size = np.c_[2*b['half'], .25*b['dims'][:,0]]
                guide = '在簧舌前端下压约 2 毫米，再向自己滑出自由端，听箱板余振。'
            else:
                # In work coordinates the suspended front faces point up.
                axes = np.array([[1.,0,0],[0,0,1],[0,-1.,0]])
                if kind == 'tubular_bell':
                    z0 = float(np.median(b['half']))
                    origin = np.array([0.,-z0,1.45])
                    centers = np.c_[b['origin'][:,0], np.zeros(core.items), b['half']-z0]
                    size = np.c_[2*b['half'], np.full(core.items,.14)]
                    guide = '向下击打管壁，沿纵向改变击点。坐标已转向管钟正面。'
                else:
                    loc = np.array([chimes.tool_pose(kind,[x,.89],self.gap,b)
                                    for x in b['origin'][:,0]])
                    loc[:,1] += radius
                    origin = np.array([0., np.median(loc[:,1]), np.median(loc[:,2])])
                    centers = (loc-origin)@axes.T
                    size = np.c_[1.3*b['half'], .16*b['dims'][:,0]]
                    self._bell_faces(b, radius)
                    guide = '向下敲击钟的正面或侧面，接触点决定各振型的强弱。'
        self.origin, self.axes = origin, axes
        self.centers, self.size, self.radius = centers, size, radius
        home,tuning = _homes(kind,centers,lift)
        if kind == 'marimba':
            # Start the finite-mass heads above their new keys, not the
            # solver's factory stand. Traverse clear of the rear bars then
            # lower to the unloaded rest height. Never skip an impact.
            settle = np.repeat(home[None], 1153, axis=0)
            t = np.arange(len(settle))/lib.RATE
            ramp = lambda a: .5-.5*np.cos(np.pi*np.clip(a,0.,1.))
            offsets = self._shanks(settle)
            offsets[:,:,:2] *= ramp(t/.14)[:,None,None]
            offsets[:,:,2] *= ramp((t-.14)/.09)[:,None]
            rest = core.advance(offsets.reshape(len(t),6))
            if np.any(rest['impact_N']) or np.any(rest['audio']):
                raise ValueError('marimba home intersects the instrument')
            self.last_velocity = rest['mallet_m_s'][-1].copy()
        zones = []
        for i,((x,y,z),(w,h)) in enumerate(zip(centers,size)):
            zone = dict(x=float(x), y=float(y), z=float(z), w=float(w), h=float(h), label=_name(kind,i))
            if kind in _KEYS:
                zone.update(pivot=[float(self.f[i]), float(pivot)], arm=float(self.arm[i]))
            zones.append(zone)
        span = max(.16, float(np.ptp(centers[:,0])+size[0,0]) * 1.09)
        self.spec = dict(origin=origin.tolist(), axes=axes.tolist(), home=home.tolist(),
                         tools=[tool]*2, radius=[radius]*2, guide=guide, zones=zones,
                         span=span, profile=profile, tuning=tuning)


    def _key_action(self, tips, pedals):
        # Position-to-travel ratio reflects the shorter moment arm at the rear.
        # The finite hemispherical pad can actually straddle adjacent keys.
        idx = self.pads[:,0].astype(int)
        _, x, y, z, w, h = self.pads.T
        px, py, pz = tips.transpose(2,0,1)[:,:,:,None]
        d2 = np.maximum(abs(px-x)-w*.5, 0.)**2 + np.maximum(abs(py-y)-h*.5, 0.)**2
        r = self.radius
        reach = np.sqrt(np.maximum(0.,r*r-d2))-r
        ratio = self.arm[idx]/np.maximum(.015, self.f[idx]-py)
        # Limit deep commands by the physical stops of each action.
        limit = {'clavichord':.0078, 'harpsichord':.0095}.get(self.kind,.010)
        travel = np.where(d2 < r*r, np.clip((z+reach-pz)*ratio, 0.,limit), 0.)
        n = len(self.centers)
        depth = travel[:,:,:n].copy()
        depth[:,:,idx[n:]] = np.maximum(depth[:,:,idx[n:]],travel[:,:,n:])
        cmd = depth.max(axis=1)
        u = np.column_stack((cmd,pedals)) if self.kind in _PIANOS else cmd
        result = self.inst.advance(u)
        # Project virtual work back to each fingertip. Two equal tips share
        # the reaction of a single key rather than doubling its drive.
        engaged = (depth==cmd[:,None,:]) & (depth>0)
        share = engaged/np.maximum(1,engaged.sum(axis=1,keepdims=True))
        loads = result['reaction'][:,:n]
        force = np.maximum(0.,loads[:,None,:]*share[1:]*ratio[1:,:,:n]).sum(axis=2).max(axis=0)
        if self.kind in _PIANOS:
            actual = result['key_m'][-1]
            contact = result['felt_N']
        else:
            actual = result['action_m'][-1]/self.ratios
            contact = result['contact_N']
        # Hand-key pressure and exciter-string contact are distinct. A slow
        # partial press can remain in physical contact without generating a note.
        strings = np.flatnonzero(contact.max(axis=0)>0.)
        touch = (loads>1.e-7) & (cmd[1:]>0.)
        active = np.flatnonzero(touch.any(axis=0))
        # Resolved finger pad positions are constrained by the moving surfaces.
        surface = z+reach[-1]-actual[idx]/ratio[-1]
        render = tips[-1].copy()
        render[:,2] = np.maximum(render[:,2], np.where(d2[-1]<r*r,surface,-np.inf).max(axis=1))
        down = np.flatnonzero(actual>.0001)
        audio, info = self._output(result, force, active, render, bool(len(active)),
                                   depths=actual.tolist(), down=down.tolist(),
                                   strike=bool(len(strings)), stringKeys=strings.tolist())
        if len(strings):
            source = {'harpsichord':'拨子触弦', 'clavichord':'触头抵弦'}.get(self.kind,'琴槌击弦')
            info['detail'] = source+' · '+'、'.join(_name(self.kind,int(i)) for i in strings)
        elif len(active):
            info['detail'] = '触键 · '+info['detail']
        return audio, info

    def _shanks(self,tips):
        u = tips + self.origin + np.array([[.09,.13,.0165],[-.09,.13,.0165]])
        u[:,:,2] = .995-u[:,:,2]
        return u

    def _bar_action(self, tips, pedals):
        x = tips + self.origin
        if self.kind == 'marimba':
            # Two 23 g heads in Cartesian space. Contact = momentum change
            # minus shank impulse, including during lateral motion.
            u = self._shanks(tips)
            limits = np.array([1.05,.72,.115])
            out = self.inst.advance(np.clip(u,-limits,limits).reshape(len(x),6))
            velocity = out['mallet_m_s']
            avg = .023*lib.RATE*np.diff(velocity,axis=0,prepend=self.last_velocity[None]) + out['reaction']
            self.last_velocity = velocity[-1].copy()
            force = np.linalg.norm(avg,axis=2).max(axis=0)
            force[force<1.e-8] = 0.
            active = np.flatnonzero(out['impact_N'].max(axis=0)>0.)
            render = out['mallet_m'][-1]-self.origin
            render[:,2] -= self.radius
            hit = bool(len(active))
        else:
            u = np.zeros((len(x),10))
            x[:,:,2] = self.rest-x[:,:,2]
            limits = np.array([1.,.7,.15])
            u[:,:6] = np.clip(x,-limits,limits).reshape(len(x),6)
            u[:,6] = {'xylophone':.71,'glockenspiel':1.,'vibraphone':.45}[self.kind]
            u[:,7] = pedals[:,2]
            if self.kind == 'vibraphone':
                u[:,8] = 145.*pedals[:,1]
            u[:,9] = pedals[:,0]
            out = self.inst.advance(u)
            force = out['impact_N'].max(axis=0)
            hit = bool(force.max()>0.)
            if 'contact_index' in out:
                ci = out['contact_index']
                active = np.unique(ci[ci>=0])
            else:
                # The older banks report independent head forces but no bar ID.
                # Attribute only measured contact instants, never a near miss.
                tick,hand = np.where(out['impact_N']>0.)
                contact = tips[tick+1,hand,:2]
                delta = np.abs(contact[:,None]-self.centers[:,:2])-self.size/2
                active = np.unique(np.sum(np.maximum(0.,delta)**2,axis=-1).argmin(axis=1))
            render = tips[-1].copy()
            render[:,2] = self.rest - out['tip_m'][-1]-self.origin[2]
        return self._output(out, force, active, render, hit)

    def _bell_faces(self, b, radius):
        # Contact chart for the central +/-60 degrees of every bronze shell.
        # Include the half-thickness and sphere radius in the normal direction.
        center = b['surface'] + (.5*b['thickness'][:,:,:,None]+radius)*b['normal']
        self.faces = center[:,:,np.arange(-8,9)] + b['origin'][:,None,None,:]

    def _bronze(self, x, y, i):
        """Invert the two-dimensional projection of each bilinear USD patch."""
        b = self.inst.core.b
        xx = x+self.origin[0]
        zz = y+self.origin[2]
        q = (xx-b['origin'][i,0])*8/b['half'][i]
        s = (b['origin'][i,2]-zz)*14/b['dims'][i,0]
        for _ in range(7):
            u = np.clip(np.floor(q).astype(int)+8, 0,15)
            v = np.clip(s.astype(int),0,13)
            a = self.faces[i,v,u]
            b1 = self.faces[i,v,u+1]-a
            c = self.faces[i,v+1,u]-a
            d = self.faces[i,v+1,u+1]-a-b1-c
            du = (np.clip(q,-8.,8.)+8-u)[...,None]
            dv = (np.clip(s,0.,14.)-v)[...,None]
            p = a+b1*du+c*dv+d*du*dv
            bx,_,bz = np.moveaxis(b1+d*dv,-1,0)
            cx,_,cz = np.moveaxis(c+d*du,-1,0)
            det = bx*cz-bz*cx
            dx, dz = xx-p[:,:,0], zz-p[:,:,2]
            q = np.clip(q,-8.,8.)+(dx*cz-dz*cx)/det
            s = np.clip(s,0.,14.)+(dz*bx-dx*bz)/det
        pos = b['origin'][i,0]+np.clip(q,-8.,8.)/12*b['half'][i]
        # Outside the reduced shell arc there is no supported contact.
        return pos, np.where(abs(q)>8., -1., s/14), p[:,:,1]+self.radius-self.origin[1]

    def _bell_action(self, tips):
        b = self.inst.core.b
        xx,yy,zz = np.moveaxis(tips,-1,0)
        i = abs(xx[:,:,None]-self.centers[:,0]).argmin(axis=2)
        radius, height = b['half'][i], b['dims'][i,0]
        if self.kind == 'bianzhong':
            pos, span, clearance = self._bronze(xx,yy,i)
        elif self.kind == 'tubular_bell':
            pos, span = xx, (b['origin'][i,2]-self.origin[2]-yy)/height
            clearance = -self.origin[1]-radius
        else:
            pos, span = xx, (b['origin'][i,1]-self.origin[1]-yy)/height
            clearance = np.zeros_like(pos)
        travel = np.clip(self.gap-zz, -.09, self.gap*1.85)
        u = np.stack((pos,span,travel,clearance),axis=2).reshape(len(pos),8)
        out = self.inst.advance(u)
        force = out['impact_N'].max(axis=0)
        ci = out['contact_index']
        active = np.unique(ci[ci>=0])
        render = tips[-1].copy()
        render[:,2] = self.gap-out['tip_m'][-1]
        return self._output(out, force, active, render, bool(len(active)))

    def _output(self, out, force, active, render, hit, **extra):
        names = [_name(self.kind,int(i)) for i in active]
        detail = '、'.join(names) if names else (
            '接触多条' if hit else '按键未触弦' if force.max()>0. else '未触及')
        return out['audio'], dict(force=force.tolist(), hit=hit, detail=detail,
                                  active=active.tolist(), renderTips=render.tolist(), **extra)

    def advance(self, tips, roll, pedals):
        tips, roll, pedals = (np.asarray(v,dtype=float) for v in (tips, roll, pedals))
        n = len(tips)
        if (tips.shape!=(n,2,3) or roll.shape!=(n,2) or pedals.shape!=(n,3) or n<2
                or not all(np.isfinite(v).all() for v in (tips,roll,pedals))
                or np.any((pedals<0.)|(pedals>1.))):
            raise ValueError('expected finite two-tip knots, two rolls and three pedals in [0,1]')
        # Head and fingertip geometry is axisymmetric. Tool roll is neutral.
        if self.kind in _KEYS:
            return self._key_action(tips, pedals)
        if self.kind in _BARS:
            return self._bar_action(tips, pedals)
        return self._bell_action(tips)


def probe(kind):
    """Short Cartesian smoke-test path only. Never consulted by advance()."""
    home = np.asarray(Adapter(kind).spec['home'])
    target = home.copy()
    target[1,2] -= {'clavichord':.018,'harpsichord':.020,'kalimba':.012}.get(
        kind, .022 if kind in _PIANOS else .026)
    t = .048 if kind in _KEYS or kind=='kalimba' else .021
    events = [(.100,*home.tolist()),(t,*target.tolist())]
    if kind=='kalimba':
        target[1,1] -= .016
        events.append((.031,*target.tolist()))
    elif kind in _KEYS:
        events.append((.090,*target.tolist()))
    else:
        events.append((.060,*target.tolist()))
    return events+[(.024,*home.tolist()),(.220,*home.tolist())]

