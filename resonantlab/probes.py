"""Rigid, multi-sphere controls for the continuum instrument.

Coordinates are in the selected surface frame (millimetres). +z points out
of the surface. Face 0 touches strings only, 1 top, 2 back, 3/4 either rib,
5 strings and top. For ribs y is depth measured from the top. A body and
all of its reactions use ONE such frame. Rotations map local column vectors
to that frame. Use a local origin at the centre of mass for feedback.

Example, driven pose sequence and a separate freely moving object::

    import numpy as np
    from scipy.spatial.transform import Rotation
    from resonantlab.continuum import Guitar, empty
    from resonantlab.probes import Probe, RigidBody
    tool = Probe.from_vertices([[-4,0,0],[0,0,0],[4,0,0]], 2, face=1)
    ctrl = empty(.04)
    u = np.linspace(0, 1, len(ctrl))
    pos = np.column_stack((0*u, -80+0*u, 8-7*np.sin(np.pi*u)))
    tool.write(ctrl, pos, Rotation.from_euler('y', .08*u[:,None]))
    result = Guitar().advance(ctrl)
    force, moment = tool.wrench(ctrl, result.force, pos)
    body = RigidBody(.02, [1e-6,2e-6,2e-6], position_mm=[0,-80,6],
                     velocity_mps=[0,0,-.5])
    instrument = Guitar()
    for _ in range(48):
        response, F, tau = body.step(instrument, tool)

Only the sampled spheres interact. Vertex sampling dilates the mesh by the
contact radius and may miss intervening features. For a fitted exterior use
explicit inset centres. The solver reports a mean force at each proxy per
tick. Moments use sphere centres at mid-tick, ignoring shear couples within
one sphere. Feedback runs at the control rate, not the acoustic substep rate.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from .continuum import RATE, TOOLS, WIDTH, empty, pads


def _arr(value, shape):
    values = np.broadcast_to(np.asarray(value, dtype=float), shape)
    if not np.isfinite(values).all():
        raise ValueError("non-finite tool parameter")
    return values


def _rotation(value, count=None):
    if isinstance(value, Rotation):
        value = value.as_matrix()
    if value is not None and np.shape(value)[-2:] != (3,3):
        raise ValueError("expected rotation matrices or scipy Rotation")
    mat = _arr(np.eye(3) if value is None else value, (3, 3) if count is None else (count, 3, 3))
    if (not np.allclose(mat.swapaxes(-2, -1) @ mat, np.eye(3), atol=2e-6, rtol=0)
            or np.any(np.linalg.det(mat) < 0)):
        raise ValueError("expected proper rotation matrices")
    return mat


def _points(p):
    p = np.asarray(p, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not len(p) or not np.isfinite(p).all():
        raise ValueError("expected nonempty finite N x 3 local positions in mm")
    return p


class Probe:
    """Up to 16 explicit spheres. Radius and material can vary per sphere."""
    def __init__(self, centers_mm, radius_mm, *, face=5, mu=.6, stiffness=4600., damping=.45):
        c = _points(centers_mm)
        n = len(c)
        if n > TOOLS or len(np.unique(c, axis=0)) != n:
            raise ValueError("provide 1..16 distinct sphere centres")
        if not isinstance(face, (int, np.integer)) or not 0 <= face <= 5:
            raise ValueError("invalid surface")
        p = np.column_stack([_arr(v, (n,)) for v in (radius_mm, 0, mu, stiffness, damping, face)])
        if (np.any(p < 0) or np.any(p > [65,90,2,80000,8,5])
                or np.any(p[:, 0] == 0) or np.any(p[:, 3] < 10)):
            raise ValueError("sphere radius or material outside continuum limits")
        self.centers_mm = c.copy()
        self.parameters = p
        self.cover_radius_mm = 0.

    @classmethod
    def from_vertices(cls, vertices_mm, radius_mm, *, max_spheres=TOOLS, **material):
        """Deterministic farthest-point sampling at least two radii apart.

        cover_radius_mm is the worst input vertex distance to its nearest
        sampled centre. Values above radius_mm indicate uncovered vertices.
        """
        if not isinstance(max_spheres, (int, np.integer)) or not 1 <= max_spheres <= TOOLS:
            raise ValueError("max_spheres must be in 1..16")
        radius = float(radius_mm)
        if not 0 < radius <= 65:
            raise ValueError("contact radius must be within (0,65] mm")
        pts = np.unique(_points(vertices_mm), axis=0)
        dist = np.full(len(pts), np.inf)
        idx = np.argmax(np.sum((pts - pts.mean(axis=0))**2, axis=1))
        chosen = []
        for _ in range(max_spheres):
            chosen.append(idx)
            d = pts - pts[idx]
            np.minimum(dist, np.einsum("ij,ij->i", d, d), out=dist)
            idx = np.argmax(dist)
            if dist[idx] < (2*radius)**2 or not dist[idx]:
                break
        result = cls(pts[chosen], radius, **material)
        result.cover_radius_mm = float(np.sqrt(dist.max()))
        return result

    def _slots(self, ctrl, start):
        if (not isinstance(ctrl, np.ndarray) or ctrl.dtype != np.float64 or
                ctrl.ndim != 2 or ctrl.shape[1] != WIDTH or len(ctrl) < 2):
            raise ValueError("expected float64 control matrix (ticks+1,150)")
        if not isinstance(start, (int, np.integer)) or not 0 <= start <= TOOLS-len(self.centers_mm):
            raise ValueError("not enough consecutive tool slots")
        return slice(start, start+len(self.centers_mm))

    def write(self, ctrl, position_mm, rotation=None, *, start=0, overwrite=False):
        """Fill fresh slots in place, preserving other tools and knob inputs."""
        slots = self._slots(ctrl, start)
        view = pads(ctrl)[:, slots]
        if not overwrite and np.any(view[:, :, 3] != 0):
            raise ValueError("occupied tool slots")
        pos = _arr(position_mm, (len(ctrl), 3))
        R = _rotation(rotation, len(ctrl))
        centers = self.centers_mm @ R.swapaxes(-1,-2) + pos[:, None, :]
        if np.any(np.abs(centers) > 2000):
            raise ValueError("tool centres outside ±2000 mm")
        view[:, :, :3] = centers
        view[:, :, 3:] = self.parameters
        return ctrl

    def wrench(self, ctrl, reaction, origin_mm, *, start=0):
        """Sum (ticks,16,3) reactions about fixed or moving origin. N, N m."""
        slots = self._slots(ctrl, start)
        r = np.asarray(reaction, dtype=float)
        if r.shape != (len(ctrl)-1, TOOLS, 3) or not np.isfinite(r).all():
            raise ValueError("expected force per tick and proxy")
        arms = pads(ctrl)[:, slots, :3] - _arr(origin_mm, (len(ctrl),3))[:,None,:]
        levers = .0005*(arms[:-1] + arms[1:])
        forces = r[:, slots]
        return forces.sum(axis=1), np.cross(levers, forces).sum(axis=1)


class RigidBody:
    """World-space momenta, body-frame inertia (diagonal or full tensor).

    No implicit gravity. Include it as an external force if required.
    A step drifts to the predicted pose, then applies the contact impulse.
    """
    def __init__(self, mass_kg, inertia_kg_m2, *, position_mm=(0,0,0), rotation=None,
                 velocity_mps=(0,0,0), angular_velocity_rad_s=(0,0,0)):
        self.mass = float(mass_kg)
        inertia = np.asarray(inertia_kg_m2, dtype=float)
        if inertia.shape == (3,):
            inertia = np.diag(inertia)
        if (not 0 < self.mass < np.inf or inertia.shape != (3,3)
                or not np.isfinite(inertia).all()
                or not np.allclose(inertia, inertia.T, rtol=1e-9, atol=1e-16)
                or np.min(np.linalg.eigvalsh(inertia)) <= 0):
            raise ValueError("mass and symmetric inertia must be positive")
        self.inv_inertia = np.linalg.inv(inertia)
        self.position_mm = _arr(position_mm, (3,)).copy()
        self.rotation = _rotation(rotation).copy()
        self.velocity_mps = _arr(velocity_mps, (3,)).copy()
        self.angular_momentum = (self.rotation @ inertia @ self.rotation.T
                                 @ _arr(angular_velocity_rad_s, (3,)))

    def _omega(self, R):
        return R @ self.inv_inertia @ R.T @ self.angular_momentum

    @property
    def angular_velocity_rad_s(self):
        return self._omega(self.rotation)

    def predict(self, dt=1/RATE):
        """Free drift with exponential midpoint orientation update."""
        if not 0 < dt < np.inf:
            raise ValueError("positive timestep required")
        R = self.rotation
        mid = Rotation.from_rotvec(.5*dt*self._omega(R)).as_matrix() @ R
        new_R = Rotation.from_rotvec(dt*self._omega(mid)).as_matrix() @ R
        return self.position_mm + 1000*dt*self.velocity_mps, new_R

    def _commit(self, pose, force, torque, dt):
        self.position_mm, self.rotation = pose
        self.velocity_mps += dt/self.mass * force
        self.angular_momentum += dt * torque

    def advance(self, force_N, torque_Nm, dt=1/RATE):
        """Advance one step using a prescribed average wrench at the COM."""
        self._commit(self.predict(dt), _arr(force_N, (3,)), _arr(torque_Nm, (3,)), dt)

    def step(self, guitar, probe, *, force_N=(0,0,0), torque_Nm=(0,0,0), ctrl=None, start=0):
        """Couple one tick to a persistent Guitar. Return response and contact wrench."""
        if ctrl is None:
            ctrl = empty(1/RATE)
        if len(ctrl) != 2:
            raise ValueError("one tick requires two control knots")
        external = _arr(force_N, (3,))
        couple = _arr(torque_Nm, (3,))
        pose = self.predict()
        pos = np.stack([self.position_mm, pose[0]])
        probe.write(ctrl, pos, np.stack([self.rotation, pose[1]]), start=start)
        response = guitar.advance(ctrl)
        f, tau = probe.wrench(ctrl, response.force, pos, start=start)
        self._commit(pose, f[0]+external, tau[0]+couple, 1/RATE)
        return response, f[0], tau[0]
