"""Free, bent steel bar. Coordinates are XYZ in metres, with +Z up."""

from functools import lru_cache
import math
from pathlib import Path

import numpy as np
from scipy.linalg import eigh
from scipy.signal import butter, sosfilt

SAMPLE_RATE = 48_000
FRAME_RATE = 480
BEATER_RADIUS = .004
BEATER_MASS = .022
IMPACT_TIME = .050
POISSON = .30
BANDWIDTH = 18_000.


def centerline(length=.18, elements=96):
    """Constant-arclength stations on two tangent 120-degree fillets."""
    radius = .085 * length
    corner = np.sqrt(3.) * radius
    straight = .84 * length - corner
    middle = length - 2 * corner
    angle = 2 * np.pi / 3
    arc = radius * angle
    s = np.linspace(0., 2 * straight + middle + 2 * arc, elements + 1)
    x = np.full_like(s, -.34 * length)
    z = np.zeros_like(s)
    for i, extent in enumerate((straight, arc, middle, arc, straight)):
        a = (i // 2) * angle
        u = np.clip(s, 0, extent)
        if i % 2:
            x += radius * (np.sin(a + u / radius) - np.sin(a))
            z += radius * (np.cos(a) - np.cos(a + u / radius))
        else:
            x += u * math.cos(a)
            z += u * math.sin(a)
        s -= extent
    return np.column_stack([x, np.zeros_like(x), z])


def _element(h, diameter, young, density):
    """Consistent local mass and stiffness of a round 3D frame element."""
    area = np.pi * diameter**2 / 4
    inertia = area * diameter**2 / 16
    shear = young / (2 * (1 + POISSON))
    k = np.zeros((12, 12))
    m = np.zeros_like(k)
    for dof, section, modulus in [(0, area, young), (3, 2 * inertia, shear)]:
        ix = np.ix_([dof, dof + 6], [dof, dof + 6])
        k[ix] = modulus * section / h * np.array([[1, -1], [-1, 1]])
        m[ix] = density * section * h / 6 * np.array([[2, 1], [1, 2]])
    for dofs, sign in [([1, 5, 7, 11], 1), ([2, 4, 8, 10], -1)]:
        ix = np.ix_(dofs, dofs)
        a = sign * h
        b = h * h
        k[ix] = young * inertia / h**3 * np.array([
            [12, 6*a, -12, 6*a], [6*a, 4*b, -6*a, 2*b],
            [-12, -6*a, 12, -6*a], [6*a, 2*b, -6*a, 4*b]])
        m[ix] = density * area * h / 420 * np.array([
            [156, 22*a, 54, -13*a], [22*a, 4*b, 13*a, -3*b],
            [54, 13*a, 156, -22*a], [-13*a, -3*b, -22*a, 4*b]])
    return k, m


def _modes(nodes, diameter, young, density):
    n = len(nodes) * 6
    k = np.zeros((n, n))
    m = np.zeros_like(k)
    for i, vector in enumerate(np.diff(nodes, axis=0)):
        h = np.linalg.norm(vector)
        x = vector / h
        y = np.array([0., 1., 0.])
        rotation = np.stack((x, y, np.cross(x, y)))
        transform = np.kron(np.eye(4), rotation)
        ke, me = _element(h, diameter, young, density)
        block = slice(i * 6, i * 6 + 12)
        k[block, block] += transform.T @ ke @ transform
        m[block, block] += transform.T @ me @ transform
    vals, vectors = eigh(k, m, subset_by_value=(-np.inf, (BANDWIDTH * 2*np.pi)**2))
    # Three translations and rotations produce no elastic sound. They still
    # contribute to the effective mass and momentum exchange during impact.
    if len(vals) < 7 or vals[6] <= 0:
        raise ValueError("No resolved elastic mode in the model bandwidth")
    vals[:6] = 0.
    return np.sqrt(vals), vectors.reshape(len(nodes), 6, -1)[:, :3, :]


@lru_cache(maxsize=12)
def _geometry(length, elements, diameter, young, density):
    nodes = centerline(length, elements)
    omega, phi = _modes(nodes, diameter, young, density)
    return nodes, omega, phi


def _contact(omega, participation, speed, diameter, young, substeps):
    """Split exact modal drift with contact kicks, including six inertial DOFs."""
    q = np.zeros_like(omega)
    v = np.zeros_like(q)
    dt = 1 / (SAMPLE_RATE * substeps)
    c = np.cos(omega * dt)
    s = dt * np.sinc(omega * dt / np.pi)
    w2s = omega**2 * s
    # Equivalent curvature approximation for a rounded steel striker.
    rstar = 1 / (1 / BEATER_RADIUS + 2 / diameter)
    estar = 1 / ((1-POISSON**2)*(1 / young + 1 / 200e9))
    stiffness = 4/3 * estar * np.sqrt(rstar)
    x = 0.
    u = speed
    force = 0.
    peak = compression = 0.
    impulse = 0.
    touching_steps = 0
    records = []
    for i in range(round(.006 * SAMPLE_RATE) * substeps):
        dv = .5 * dt * force
        v += participation * dv
        u -= dv / BEATER_MASS
        q, v = c*q + s*v, c*v - w2s*q
        x += dt * u
        delta = max(0., x - q @ participation)
        force = stiffness * delta**1.5
        dv = .5 * dt * force
        v += participation * dv
        u -= dv / BEATER_MASS
        impulse += dt * force
        peak = max(peak, force)
        compression = max(compression, delta)
        touching_steps += int(force > 0.)
        if (i + 1) % substeps == 0:
            records.append((q.copy(), v.copy(), x, force))
    if force > 0. or u >= 0.:
        raise ArithmeticError("Contact did not separate within six milliseconds")
    initial = BEATER_MASS * speed**2 / 2
    rigid = float(v[:6] @ v[:6] / 2)
    elastic = float((v[6:] @ v[6:] + (omega*q) @ (omega*q)) / 2)
    rebound = BEATER_MASS * u**2 / 2
    info = dict(peak_force_n=float(peak), impulse_ns=float(impulse),
                contact_ms=1000 * touching_steps * dt,
                max_compression_m=float(compression), rebound_speed_m_s=float(u),
                kinetic_input_j=initial, rigid_j=rigid, elastic_j=elastic,
                rebound_j=float(rebound), energy_ratio=float((rigid+elastic+rebound)/initial),
                contact_hz=SAMPLE_RATE*substeps, hertz_n_m32=float(stiffness))
    return records, info


def simulate(length=.18, diameter=.010, speed=.9, position=.17, duration=2.5,
             miss=False, elements=96, young=200e9, density=7850.,
             substeps=32, loss=1., pickup=.44, frame_rate=FRAME_RATE):
    """Strike a free triangle. A fraction of arc length specifies the impact point."""
    if not all(np.isfinite(v) for v in
               (length, diameter, speed, position, duration, elements, young, density, substeps, loss, pickup)):
        raise ValueError("Parameters must be finite")
    if not (.1 <= length <= .35 and .004 <= diameter <= min(.015, .085 * length)
            and 0 <= speed <= 3 and 0 <= position <= 1 and 0 <= pickup <= 1
            and .08 <= duration <= 20 and 20e9 <= young <= 300e9 and 1800 <= density <= 11000
            and .1 <= loss <= 20 and isinstance(elements, int) and 24 <= elements <= 320
            and isinstance(substeps, int) and 8 <= substeps <= 256):
        raise ValueError("Triangle parameter outside supported domain")
    if not isinstance(frame_rate, int) or frame_rate <= 0 or SAMPLE_RATE % frame_rate:
        raise ValueError("frame_rate must be a positive divisor of 48000")
    nodes, omega, phi = _geometry(length, elements, diameter, young, density)
    hit = position * elements
    i = min(int(hit), elements-1)
    frac = hit-i
    point = (1-frac)*nodes[i]+frac*nodes[i+1]
    tangent = nodes[i+1]-nodes[i]
    tangent /= np.linalg.norm(tangent)
    normal = np.cross(tangent, [0., 1., 0.])
    direction = .8 * normal + np.array([0., .6, 0.])
    participation = direction @ ((1-frac)*phi[i]+frac*phi[i+1])
    samples = round(duration*SAMPLE_RATE)
    onset = round(IMPACT_TIME*SAMPLE_RATE)
    tt = (np.arange(samples) - onset) / SAMPLE_RATE
    force = np.zeros(samples)
    # Translate the tip along the contact normal. Limit follow-through travel
    # for display after the collision; it does not drive the resonator again.
    travel = np.minimum(tt, 0.) * speed
    offset = .025 if miss else 0.
    audio = np.zeros(samples)
    times = np.arange(0, samples, SAMPLE_RATE//frame_rate)
    displacements = np.zeros((len(times),len(nodes),3))
    info = dict(peak_force_n=0., impulse_ns=0., contact_ms=0.,
                kinetic_input_j=BEATER_MASS*speed**2/2, elastic_j=0.,
                energy_ratio=None, contact_hz=SAMPLE_RATE*substeps)
    w = omega[6:]
    # Parallel viscous and internal stiffness losses, in reciprocal seconds.
    decay = loss * (.86 + .5 * 5.0e-9 * w**2)
    if np.any(decay >= w):
        raise ValueError("Damping exceeds underdamped model range")
    if speed and not miss:
        records, info = _contact(omega, participation, speed, diameter, young, substeps)
        end = onset + len(records)
        q = np.array([r[0][6:] for r in records])
        v = np.array([r[1][6:] for r in records])
        force[onset+1:end+1] = [r[3] for r in records]
        # Coordinates relative to the rigid motion at the struck bar point.
        travel[onset+1:end+1] = [r[2] - r[0][:6] @ participation[:6] for r in records]
        rebound = info['rebound_speed_m_s'] - records[-1][1][:6] @ participation[:6]
        free_time = np.arange(1, samples-end) / SAMPLE_RATE
        travel[end+1:] = travel[end] + np.maximum(-.065, rebound*free_time)
        # A vibration pickup measures velocity in a fixed direction. A finite
        # sensing footprint suppresses modes changing sign across the pickup.
        arc = np.linalg.norm(np.diff(nodes,axis=0),axis=1).sum()
        distance = arc*(np.linspace(0.,1.,len(nodes))-pickup)
        weights = np.exp(-.5*(distance/.006)**2)
        response = (weights/weights.sum()) @ (np.array([.4,.8,.4472135955]) @ phi[:,:,6:])
        audio[onset+1:end+1] = v @ response
        # Exact homogeneous solution from the complete final contact state.
        wd = np.sqrt(w*w-decay*decay)
        coeff = q[-1] - 1j*(v[-1]+decay*q[-1])/wd
        pole = -decay+1j*wd
        for start in range(end+1,samples,8192):
            stop = min(start+8192,samples)
            t = (np.arange(start, stop)-end)/SAMPLE_RATE
            audio[start:stop] = (np.exp(t[:,None]*pole) @ (coeff*pole*response)).real
        q_frames = np.zeros((len(times), len(w)))
        transient = (times>onset)&(times<=end)
        q_frames[transient] = q[times[transient]-onset-1]
        ring = times > end
        q_frames[ring] = (np.exp((times[ring,None]-end)/SAMPLE_RATE*pole)*coeff).real
        displacements = (q_frames @ phi[:,:,6:].reshape(-1,len(w)).T).reshape(displacements.shape)
        # Fixed transducer bandlimit and volts per m/s; no per-strike AGC.
        audio = 1.25 * sosfilt(butter(3,15500.,fs=SAMPLE_RATE,output='sos'),audio)
    elif miss:
        travel = -np.abs(tt) * speed
    mallet = point + (travel[times,None]-diameter/2-BEATER_RADIUS-offset)*direction
    arc = float(np.linalg.norm(np.diff(nodes,axis=0),axis=1).sum())
    info.update(length=length, diameter=diameter, speed=speed, position=position, pickup=pickup,
                young_pa=young, density_kg_m3=density, mass_kg=np.pi*diameter**2/4*arc*density,
                elements=elements, arc_length_m=arc, loss=loss, miss=bool(miss), beater_mass_kg=BEATER_MASS,
                frequencies_hz=(w/(2*np.pi)).tolist(), decay_per_s=decay.tolist(),
                peak_deflection_m=float(np.max(np.linalg.norm(displacements,axis=2))),
                sensor='directional structural velocity proxy, fixed gain 1.25 s/m')
    return dict(audio=audio, sample_rate=SAMPLE_RATE, meta=info, nodes=nodes.copy(),
                displacements=displacements, mallet=mallet, force=force, frame_rate=frame_rate,
                direction=direction, strike_point=point, mallet_radius=BEATER_RADIUS)


def measure_mode(audio, sample_rate=SAMPLE_RATE, band=(750.,1000.)):
    """Estimate one isolated partial from recorded samples only."""
    data = np.asarray(audio, float)
    if data.ndim != 1 or len(data) < .35 * sample_rate or not np.isfinite(data).all():
        raise ValueError("Need a finite mono recording of at least 350 ms")
    if not 0 < band[0] < band[1] < sample_rate/2:
        raise ValueError("Invalid band")
    ring = data[round(.07*sample_rate):]
    nfft = 1 << math.ceil(math.log2(len(ring)*4))
    mag = np.abs(np.fft.rfft(np.hanning(len(ring))*ring, n=nfft))
    hz = np.fft.rfftfreq(nfft,1./sample_rate)
    peaks = np.where((mag[1:-1]>mag[:-2]) & (mag[1:-1]>mag[2:]))[0] + 1
    candidates = peaks[(hz[peaks]>=band[0]) & (hz[peaks]<=band[1])]
    if not len(candidates):
        raise ValueError("No peak in selected band")
    k = candidates[np.argmax(mag[candidates])]
    if mag[k] < max(1.e-10, .002*mag.max()):
        raise ValueError("Partial is below the detector threshold")
    a,b,c = np.log(np.maximum(mag[k-1:k+2],1.e-16))
    return float((k + .5*(a-c)/(a-2*b+c))*sample_rate/nfft)


def tune_length(target_hz=880., length=.18, tolerance_cents=.25, *,
                max_steps=6, band=(750.,1000.), **kwargs):
    """Redesign nominal side length to place a measured partial inside a target band."""
    if not band[0]<target_hz<band[1] or tolerance_cents<=0 or max_steps<1:
        raise ValueError("Target must lie inside the tracking band")
    history=[]
    for _ in range(max_steps):
        result = simulate(length=length,**kwargs)
        measured = measure_mode(result['audio'],result['sample_rate'],band)
        cents = 1200*math.log2(measured/target_hz)
        history.append(dict(length_m=length,measured_hz=measured,error_cents=cents))
        if abs(cents)<=tolerance_cents:
            return result,history
        # The bending dominated branch scales approximately as 1 / L**2.
        length = length*math.sqrt(measured/target_hz)
    raise RuntimeError(f"Mode did not converge: {history}")


def _tube(points, radius, facets=24):
    """Swept solid with transported normals and planar end caps."""
    tangents=np.gradient(np.asarray(points,float),axis=0)
    tangents/=np.linalg.norm(tangents,axis=1)[:,None]
    seed=np.eye(3)[np.argmin(abs(tangents[0]))]
    u=np.empty_like(tangents)
    for i,t in enumerate(tangents):
        seed=seed-t*(t@seed)
        seed/=np.linalg.norm(seed)
        u[i]=seed
    v=np.cross(tangents,u)
    a=np.arange(facets)*(2*np.pi/facets)
    normals=(u[:,None,:]*np.cos(a)[None,:,None]+v[:,None,:]*np.sin(a)[None,:,None])
    vertices=np.asarray(points)[:,None,:]+radius*normals
    faces=[]
    for ring in range(len(points)-1):
        for j in range(facets):
            a=ring*facets+j
            b=ring*facets+(j+1)%facets
            faces.append([a,b,b+facets,a+facets])
    faces.append(list(range(facets-1,-1,-1)))
    faces.append(list(range((len(points)-1)*facets,len(points)*facets)))
    return vertices.reshape(-1,3),normals.reshape(-1,3),faces


def export_usd(filename=None, *, length=.18, diameter=.010, speed=.9, position=.17,
               young=200.e9, density=7850., elements=96):
    """Standalone metric USD with a replaceable striker and replayable FEM metadata."""
    from pxr import Gf, Usd, UsdGeom, UsdShade, Sdf, Vt

    result=simulate(length=length, diameter=diameter, speed=speed, position=position, young=young,
                    density=density, elements=elements, duration=.08)
    stage=Usd.Stage.CreateNew(str(Path(filename).resolve())) if filename else Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage,1.)
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    root=UsdGeom.Xform.Define(stage,'/Triangle').GetPrim()
    stage.SetDefaultPrim(root)
    for k,val in dict(length=length,diameter=diameter,speed=speed,position=position,young=young,
                      density=density).items():
        root.CreateAttribute('acoustic:'+k,Sdf.ValueTypeNames.Double).Set(float(val))
    root.CreateAttribute('acoustic:elements',Sdf.ValueTypeNames.Int).Set(elements)
    root.CreateAttribute('acoustic:solver',Sdf.ValueTypeNames.String).Set('resonantlab.triangle.simulate')
    UsdGeom.Scope.Define(stage,'/Triangle/Looks')

    def material(name,color,metal,rough):
        mat=UsdShade.Material.Define(stage,'/Triangle/Looks/'+name)
        shader=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild('Shader'))
        shader.CreateIdAttr('UsdPreviewSurface')
        shader.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
        shader.CreateInput('metallic',Sdf.ValueTypeNames.Float).Set(metal)
        shader.CreateInput('roughness',Sdf.ValueTypeNames.Float).Set(rough)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),'surface')
        return mat,color
    steel=material('BrushedSteel',(.63,.68,.72),.92,.21)
    grip=material('GraphiteGrip',(.028,.041,.056),.14,.39)
    ferrule=material('Brass',(.69,.39,.12),.87,.24)
    cord=material('BraidedCord',(.085,.127,.14),.0,.64)

    def finish(shape,look):
        mat,color=look
        shape.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(mat)

    def tube(path,points,r,look,facets=24):
        vs,ns,fs=_tube(points,r,facets)
        mesh=UsdGeom.Mesh.Define(stage,'/Triangle/'+path)
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(vs.astype(np.float32)))
        mesh.CreateFaceVertexCountsAttr([len(face) for face in fs])
        mesh.CreateFaceVertexIndicesAttr([idx for face in fs for idx in face])
        mesh.CreateSubdivisionSchemeAttr('none')
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(ns.astype(np.float32)))
        mesh.SetNormalsInterpolation('vertex')
        mesh.CreateExtentAttr([Gf.Vec3f(*vs.min(axis=0)),Gf.Vec3f(*vs.max(axis=0))])
        finish(mesh,look)
        return mesh
    nodes=result['nodes']
    bar=tube('Bar',nodes,.5*diameter,steel,40)
    bar.GetPrim().CreateAttribute('acoustic:centerline',Sdf.ValueTypeNames.Point3fArray).Set(
        Vt.Vec3fArray.FromNumpy(nodes.astype(np.float32)))
    beater=UsdGeom.Xform.Define(stage,'/Triangle/Beater')
    beater.AddTranslateOp().Set(Gf.Vec3d(*result['mallet'][0]))
    d=result['direction']
    tip=UsdGeom.Sphere.Define(stage,'/Triangle/Beater/Tip')
    tip.CreateRadiusAttr(BEATER_RADIUS)
    finish(tip,steel)
    tube('Beater/Shaft',[-.002*d,-.145*d],.0022,steel)
    tube('Beater/Grip',[-.145*d,-.209*d],.0047,grip)
    for i,a in enumerate((.143,.204)):
        tube('Beater/Collar'+str(i),[-a*d,-(a+.003)*d],.00495,ferrule)
    for i in range(9):
        a=.152+i*.0057
        tube('Beater/Ridge'+str(i),[-a*d,-(a+.0012)*d],.00496,grip)
    apex=nodes[np.argmax(nodes[:,2])]
    radius=.5*diameter+.0009
    bend=np.linspace(0.,np.pi,25)
    loop=[apex+[0.,-radius,.055]]
    loop.extend(apex+[0.,-radius*np.cos(t),-radius*np.sin(t)] for t in bend)
    loop.append(apex+[0.,radius,.055])
    tube('SuspensionLoop',loop,.00073,cord,12)
    tube('SuspensionClip',[apex+[0.,-radius,.055],apex+[0.,radius,.055]],.0011,ferrule)
    if filename:
        stage.GetRootLayer().Save()
    return stage
