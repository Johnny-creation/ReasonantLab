"""Cartesian string contacts. All lengths are metres in a right-handed frame.

Kernels own their vibration histories. The bridge is to the player's right.
The UI sends the lowest point of each tool; a spherical pick is specified to
the solver by its centre. Bow and force-input stop contacts use compliant
proxies; reaction for those stops is an estimate, not a measured constraint.
"""
from __future__ import annotations

import numpy as np

from . import library as lib
from . import bowed, courses, erhu, fretted, six, strings7_arch, strings7_hu
from . import strings7_pluck as pluck
from . import zither

KINDS = tuple(k for k, v in lib.TYPES.items() if 0 <= v["group"] <= 5)
GUITARS = ("steel_guitar", "classical_guitar", "electric_guitar")
ARCH = (*bowed.SCALE, *strings7_arch.SCALE)
HU = ("erhu", *strings7_hu.SPEC)

# Nominal open strings, not oscillator frequencies. Flat bows span both
# central strings. These descriptions are not passed to the solver.
_OPEN = {
    'steel_guitar': 'A3', 'classical_guitar': 'B3', 'electric_guitar': 'B3',
    'pipa': 'E3', 'guzheng': 'D4', 'guqin': 'G2', 'harp': 'C4',
    'ukulele': 'C4', 'zhongruan': 'D3', 'mandolin': 'D4 双弦',
    'electric_bass': 'A1', 'violin': 'D4、A4', 'viola': 'G3、D4',
    'cello': 'G2、D3', 'double_bass': 'A1、D2', 'erhu': 'D4',
    'zhonghu': 'G3', 'gaohu': 'G4', 'banhu': 'A4',
}


def _lines(kind):
    """Rest centrelines in the original USD/preview coordinates, plus radii."""
    if kind in GUITARS:
        if kind == "steel_guitar":
            length, spacing, taper, diameter = .647909716, 10.8, 3.6, six.D
        else:
            length, spacing, taper, _, _, gauges, *_ = fretted.data(kind)
            diameter = np.array(gauges) * .0254
        r = diameter / 2
        lane = (2.5 - np.arange(6)) * .001
        a = np.column_stack((0*r, lane*spacing, .0118475+r))
        b = np.column_stack((0*r+length, lane*(spacing-taper), .0058475+r))
    elif kind in courses.KINDS:
        s = courses.strings(kind)
        r = s[:, 7] / 2
        a = np.column_stack((0*r, s[:, 0], s[:, 2]))
        b = np.column_stack((0*r+courses.limits(kind)[0], s[:, 1], s[:, 3]))
    elif kind in zither.COUNTS:
        s = zither.strings(kind)
        r = s[:, 3]
        a = np.column_stack((0*r, s[:, 1], 0*r+zither.PLANE[kind]))
        b = a.copy()
        b[:, 0] = s[:, 0]
    elif kind in pluck.COUNTS:
        s = pluck.strings(kind)
        r = s[:, 7]
        a = s[:, [1, 2, 4]]
        b = s[:, [1, 3, 5]]
        b[:, 0] += s[:, 0]
        if kind == 'harp':
            a, b = a[:, [1, 2, 0]], b[:, [1, 2, 0]]
    elif kind in ARCH:
        # Identical circular bridge and projected nut to the two USD builders.
        if kind in bowed.SCALE:
            length, body = bowed.SCALE[kind], bowed.BODY[kind]
            r = bowed.string_data(kind)[:, 1]
            theta = np.radians(bowed.ANGLES[kind])
        else:
            length, body = strings7_arch.SCALE[kind], strings7_arch.BODY[kind]
            r = strings7_arch.strings(kind)[:, 1]
            theta = np.radians(strings7_arch.ANGLE[kind]*np.arange(-3, 4, 2))
        arch, height, radius = body[3:6]
        half = dict(violin=.0082, viola=.0089, cello=.015, double_bass=.0156)[kind]
        fall = .116 if kind in ('cello', 'double_bass') else .105
        y = radius*np.sin(theta)
        z = arch + height + radius*(np.cos(theta)-1)
        ny = half*np.linspace(-1., 1., 4)
        nz = arch + height - fall*length - .5*ny**2/radius
        nx = np.sqrt(length**2-(ny-y)**2-(nz-z)**2)
        a = np.column_stack((0*r, y, z+r))
        b = np.column_stack((nx, ny, nz+r))
    elif kind in HU:
        if kind == 'erhu':
            length, width, rise = erhu.LENGTH, erhu.SPACING, erhu.BRIDGE_HEIGHT
            r = erhu.STRINGS[:, 1]
        else:
            h = strings7_hu.SPEC[kind]
            length, width, rise = h.L, h.spacing, h.bridge
            r = np.array(strings7_hu.STRING[kind])[:, 1]
        a = np.column_stack((0*r+rise, [-width/2, width/2], 0*r))
        b = a.copy()
        b[:, 2] = length
    else:
        raise KeyError(kind)
    return a, b, r


def _layout(kind):
    a, b, r = _lines(kind)
    if kind in HU:
        axes = np.array([[0., 0, -1], [1., 0, 0], [0., -1, 0]])
    elif kind == 'harp':
        axes = np.array([[0., 0, -1], [-1., 0, 0], [0., 1, 0]])
    else:
        dx, _, dz = np.mean(b-a, axis=0)
        c, s = np.array([dx, -dz])/np.hypot(dx, dz)
        axes = np.array([[-c, 0, s], [0., -1, 0], [s, 0, c]])
    middle = (a.min(0)+b.max(0))/2
    if kind == 'guzheng':
        middle[0] = .5*zither.RAIL
    # Origin in the string plane, measured in the assembled frame.
    idx = 0 if kind in HU else (len(a)-1)//2
    if kind == 'harp':
        idx = 14
    if kind in GUITARS:
        idx = 4
    f = .105 if kind in ARCH else .17
    if kind in HU:
        f = (.062 if kind == 'erhu' else .079)/b[0, 2]
    if kind == 'harp':
        f = .39
    target = a[idx]*(1-f) + b[idx]*f
    origin = middle + axes[2]*((target-middle)@axes[2]+r[idx])
    A, B = (a-origin)@axes.T, (b-origin)@axes.T
    zones = []
    for j, (p, q, radius) in enumerate(zip(A, B, r)):
        x, y, z = p*(1-f)+q*f
        label = f'第 {j+1} 弦'
        if kind in HU:
            label = ('内弦', '外弦')[j]
        if kind in GUITARS:
            label = f'第 {6-j} 弦'
        if kind == 'mandolin':
            label = f'第 {j//2+1} 组 · {j%2+1}'
        zones.append(dict(x=float(x), y=float(y), z=float(z+radius),
                          w=float(abs(q[0]-p[0])), h=.0025 if kind=='mandolin' else .006,
                          label=label, a=p.tolist(), b=q.tolist(), radius=float(radius)))
    right = (target-origin)@axes.T
    left = .24*A[idx]+.76*B[idx]
    tools, radii = ['finger', 'pick'], [.0041, .002]
    tuning = f'右手空弦 {_OPEN[kind]} · 左手按弦'
    guide = '右手贴弦下压约 1 毫米，再沿 Y 横拨。左手在靠琴枕处按弦并滑动。'
    if kind in GUITARS:
        radii[1] = .0012
        fret = 3 if kind == 'steel_guitar' else 1
        # Contact patch near the fret crown, no change to the line, gauges
        # or tensions. With the finger raised only the open string is heard.
        behind = .011 if kind == 'steel_guitar' else .0005
        fraction = 2.**(-fret/12)+behind/b[idx, 0]
        left = A[idx]+fraction*(B[idx]-A[idx])
        depth = 2.4 if kind == 'steel_guitar' else 2.0
        tuning = f'右手空弦 {_OPEN[kind]} · 左手第 {fret} 品压至 −{depth:.1f} mm 试 C4'
    if kind == 'guzheng':
        left = B[idx].copy()
        left[0] -= .18
        guide = '右手在琴码右侧沿 Y 横拨，左手在同弦琴码左侧下压改变张力。'
        for z in zones:
            z['rear'] = [float(middle[0]-zither.RAIL), z['y'], z['b'][2]]
    if kind == 'harp':
        left = .8*A[7]+.2*B[7]
        tuning = '右手空弦 C4 · 左手整排制音'
        radii = [.008, .0024]
        guide = '右手沿 Y 横拨。左手在距音板约两成弦长处按下，控制整排制音。'
    if kind == 'guqin':
        radii[1] = .0024
    if kind in ARCH or kind in HU:
        tools[1] = 'bow'
        radii = [.006, .00028 if kind in HU else .0006]
        right[1] = 0.
        guide = ('右手在琴码内侧沿 Y 运弓。浅压贴内弦，再压约 4 毫米贴外弦，左手按弦。'
                 if kind in HU else '右手轻压并沿 Y 运弓，滚转选弦或拉双音。左手靠琴枕按弦。')
    span = max(.64, 1.46*float(abs(B[:, 0].min()-A[:, 0].max())))
    if kind == 'guzheng':
        span = 1.60
    if kind in HU:
        span = .89
    if kind in ARCH:
        span = max(span, .89)
    right[2] = .014
    left[2] = .016
    spec = dict(origin=origin.tolist(), axes=axes.tolist(), home=[left.tolist(), right.tolist()],
                tools=tools, radius=radii, zones=zones, span=span, guide=guide, tuning=tuning)
    if tools[1] == 'bow':
        spec['bowAxis'] = [0., 1., 0.]
        spec['bowLength'] = .69 if kind in ARCH else .80
    if kind in GUITARS:
        # Transverse capsule. A spherical pad alone lets the loaded string
        # creep around its edge during a sustained stop.
        spec['padHalfSpan'] = .0018
        spec['guide'] = '试中央 Do 时先切左手，按提示缓慢调低 Z 并保持，再切右手拨第二弦。'
    return spec, A, B, r


def _peak(v):
    return float(np.linalg.norm(v, axis=1).max())


def _velocity(a):
    return np.diff(a, axis=0, prepend=a[:1])*lib.RATE


class Adapter:
    """Persistent 2400 Hz controller. A block shares exactly one endpoint."""
    def __init__(self, kind):
        self.kind = kind
        self.spec, self.a, self.b, self.r = _layout(kind)
        self.axes = np.array(self.spec['axes'])
        self.origin = np.array(self.spec['origin'])
        self.inst = lib.create(kind)
        self.lengths = np.linalg.norm(self.b-self.a, axis=1)
        self.previous = None

    def _sections(self, x):
        t = (x[:, None]-self.a[:, 0])/(self.b[:, 0]-self.a[:, 0])
        y = self.a[:, 1]+t*(self.b[:, 1]-self.a[:, 1])
        z = self.a[:, 2]+t*(self.b[:, 2]-self.a[:, 2])
        return t, y, z

    def _stop(self, p, stiffness, cap, rear=False):
        t, y, z = self._sections(p[:, 0])
        if rear:
            # The rear span of each zheng wire starts at its own bridge.
            end = self.origin[0]-zither.RAIL
            t = (p[:, 0, None]-self.b[:, 0])/(end-self.b[:, 0])
        radius = self.spec['radius'][0]
        d = np.hypot(p[:, 1, None]-y, np.maximum(0., p[:, 2, None]+radius-z))
        force = stiffness*np.maximum(0., self.r+radius-d)
        return t, np.where((t>0.) & (t<1.), np.minimum(force, cap), 0.)

    def _bow(self, left, right, roll):
        hu = self.kind in HU
        u = np.zeros((len(right), 7 if hu else 17))
        t, y, z = self._sections(right[:, 0])
        L = self.lengths[0]
        speed = _velocity(right)
        theta = np.clip(roll, -1.1, 1.1)
        c, s = np.cos(theta), np.sin(theta)
        lateral = y-right[:, 1, None]
        height = z-right[:, 2, None]
        gap = lateral*c[:, None]+height*s[:, None]
        reach = np.abs(gap)<self.spec['bowLength']/2
        u[:, 0] = np.clip((speed[:, 1]*c+speed[:, 2]*s)*(1 if hu else -1),
                          -1.8, 1.8)
        x = np.mean(t, axis=1)*L
        ft, load = self._stop(left, 1350., 6.)
        if hu:
            # Hair is trapped. Normal displacement relative to the mid-plane
            # changes signed drive; the native carriage still has to traverse
            # its compliant gap before any force can be transferred.
            half = (z[:, 0]-z[:, 1])/2
            depth = (height*c[:, None]-lateral*s[:, None]).mean(1)
            spring = 270.*depth
            window = np.clip((half+.0003-np.abs(depth))/.0008, 0., 1.)
            contact = reach.all(1) & (x >= .055) & (x <= .20)
            u[:, 1] = np.where(contact, spring*window, 0.)
            u[:, 2] = np.clip(x, 0., .20)
            stop = (1-ft.mean(1))*L
            u[:, 3] = np.clip(stop, 0., .32)
            u[:, 4] = np.where((stop>0.) & (stop<=.32), load.max(1), 0.)
        else:
            # Signed distances from the finite ribbon to all four tubes.
            # The native solver distributes this load on the deflected arch.
            depth = height*c[:, None]-lateral*s[:, None]+self.r
            penetration = np.where(reach, np.maximum(depth, 0.), 0.)
            press = (850. if L>.5 else 530.)*penetration.max(1)
            u[:, 1] = np.where((x>.005) & (x<.55*L), np.minimum(press, 2.6), 0.)
            u[:, 2] = np.clip(x, 0., .55*L)
            u[:, 3] = np.degrees(theta)
            stop = (1-ft)*L
            u[:, 4:8] = np.clip(stop, 0., .79*L)
            u[:, 8:12] = np.where((stop>0.) & (stop<=.79*L), load, 0.)
        return u

    def _pluck(self, tips):
        kind = self.kind
        left, right = tips.transpose(1, 0, 2)
        # Physical sockets in the asset frame. Never quantise to a lane.
        centers = tips.copy()
        centers[:, :, 2] += self.spec['radius']
        l, r = (centers@self.axes+self.origin).transpose(1, 0, 2)
        rl, rr = self.spec['radius']
        if kind in GUITARS:
            u = np.zeros((len(tips), 150))
            u[:, :3], u[:, 9:12] = np.clip(r*1000, -2000, 2000), np.clip(l*1000, -2000, 2000)
            u[:, 3:9] = [rr*1000, 0., .32, 11400., .18, 0.]
            u[:, 12:18] = [rl*1000, self.spec['padHalfSpan']*1000, .96, 7300., .61, 0.]
        elif kind in courses.KINDS:
            u = np.zeros((len(tips), 11))
            u[:, :3], u[:, 4:7] = np.clip(r, -1.5, 1.5), np.clip(l, -1.5, 1.5)
            u[:, 3], u[:, 7], u[:, 10] = rr, rl, .5
        elif kind == 'harp':
            u = np.zeros((len(tips), 5))
            u[:, :3], u[:, 3] = np.clip(r, -2., 2.), rr
            t, load = self._stop(left, 520., 4.)
            u[:, 4] = (load*np.clip(1-np.abs((t-.2)*self.lengths)/.013, 0., 1.)).max(1)
        else:
            u = np.zeros((len(tips), 9))
            u[:, :3], u[:, 3], u[:, 4:6] = r, rr, l[:, :2]
            lower = np.array([-.1, -.3, -.04, 0., 0., -.3])
            upper = np.array([1.5, .3, .1, .005, 1.5, .3])
            if kind in zither.COUNTS:
                u[:, 2] -= zither.PLANE[kind]
                u[:, :6] = np.clip(u[:, :6], lower, upper)
            else:
                u[:, :3] = np.clip(u[:, :3], -2., 2.)
                u[:, 4:6] = np.clip(u[:, 4:6], -1.4, 1.4)
            _, load = self._stop(left, 1350., 6., rear=kind=='guzheng')
            u[:, 6] = load.max(1)
            u[:, 7] = np.minimum(4., .80*u[:, 6])*np.tanh(_velocity(l[:, 1])/.065)
        return u

    def _travel(self, p, roll):
        """Tool travel stops, not an acoustic collision model for the shell.

        Limit vertical tool travel before evaluating contacts. For arched
        strings the ribbon is supported by the highest tube along its slope.
        """
        q = p.copy()
        # Maximum commanded travel beneath the rest plane of this fixture.
        q[:, 0, 2] = np.maximum(q[:, 0, 2], -.0065)
        if self.kind in ARCH:
            t, y, z = self._sections(q[:, 1, 0])
            c = np.cos(np.clip(roll, -1.1, 1.1))[:, None]
            slope = np.tan(np.clip(roll, -1.1, 1.1))[:, None]
            delta = y-q[:, 1, 1, None]
            supported = (np.abs(delta)<self.spec['bowLength']*.5*c) & (t>0.) & (t<1.)
            floor = z-delta*slope+(self.r-.0035)/c
            q[:, 1, 2] = np.maximum(q[:, 1, 2], np.where(supported, floor, -np.inf).max(1))
        else:
            # With the hair captive a deeper stroke rests against the far
            # string. It cannot pass through and become silent below it.
            limit = (self.a[0, 2]-self.a[1, 2]-.00035) if self.kind in HU else .0035
            q[:, 1, 2] = np.maximum(q[:, 1, 2], -limit)
        return q

    def advance(self, tips, roll, pedals):
        tips = np.asarray(tips, dtype=float)
        roll = np.asarray(roll, dtype=float)
        if (tips.ndim != 3 or tips.shape[1:] != (2, 3) or len(tips)<2
                or roll.shape != tips.shape[:2] or not np.isfinite(tips).all()
                or not np.isfinite(roll).all()):
            raise ValueError('expected finite two-hand Cartesian and roll knots')
        if self.previous is not None and not np.allclose(tips[0], self.previous, atol=1e-10, rtol=0.):
            raise ValueError('end effector trajectory must be continuous')
        k = self.kind
        bowed_tool = k in ARCH or k in HU
        q = self._travel(tips, roll[:, 1])
        u = self._bow(q[:, 0], q[:, 1], roll[:, 1]) if bowed_tool else self._pluck(q)
        if self.inst.end is not None:
            u[0] = self.inst.end
        data = self.inst.advance(u)
        self.previous = tips[-1].copy()
        reaction = data['reaction']
        render = q[-1].copy()
        if k in GUITARS:
            L, R = _peak(reaction[:, 1]), _peak(reaction[:, 0])
            activity = data['wire'][:, :, 11]
        elif k in courses.KINDS:
            L, R = _peak(reaction[:, 3:]), _peak(reaction[:, :3])
            activity = data['pick_peak_N']+data['finger_peak_N']
            render[1] = (data['pick_m'][-1]-self.origin)@self.axes.T
            render[1, 2] -= self.spec['radius'][1]
        elif bowed_tool:
            L = float((u[:, 4] if k in HU else u[:, 8:12].sum(1)).max())
            R = _peak(reaction)
            activity = data['normal_N']
            if k in ARCH:
                activity = activity+u[1:, 8:12]
            elif np.any(activity[-1]>1.e-6):
                # The solved carriage may lag its drive or hit the other side.
                angle = np.clip(roll[-1, 1], -1.1, 1.1)
                render[1, 2] = (self.origin[1]-data['hair_m'][-1]
                                + render[1, 1]*np.tan(angle)-self.spec['radius'][1])
        elif k == 'harp':
            L, R = float(u[:, 4].max()), _peak(reaction)
            activity = data['pick_N']
        else:
            L, R = _peak(reaction[:, 2:]), _peak(reaction[:, :2])
            activity = data['pick_N']+data['finger_N' if k=='guqin' else 'left_N']
        active = np.flatnonzero(activity.max(0)>1.e-6).tolist()
        msg = '、'.join(self.spec['zones'][i]['label'] for i in active)
        if L>1.e-6 and (bowed_tool or k=='harp'):
            msg += (' · ' if msg else '')+('制音估算' if k=='harp' else '左手估算')
        return data['audio'], dict(force=[L, R], hit=max(L, R)>1.e-6, active=active,
                                   renderTips=render.tolist(), detail=msg or '未触弦')


def probe(kind):
    """Bench trajectory only. Not consulted by the adapter."""
    spec, *_ = _layout(kind)
    left, right = np.array(spec['home'])
    rows = []
    def step(seconds, offset, height):
        tip = right.copy()
        tip[1] += offset
        tip[2] = height
        rows.append((seconds, left.tolist(), tip.tolist()))
    if kind in ARCH or kind in HU:
        step(.10, -.040, .009)
        step(.06, -.040, -.0009)
        step(.30, .040, -.0009)
        step(.10, .052, .012)
    else:
        step(.08, -.004, .006)
        step(.04, -.004, -.0012)
        step(.04, .004, -.0012)
        step(.08, .004, .010)
    return rows
