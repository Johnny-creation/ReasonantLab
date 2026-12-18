#ifndef RESONANTLAB_PEG_H
#define RESONANTLAB_PEG_H

/* One geared machine head and the two elastic spans on either side of its
 * nut. SI units. Persistent per string, with the initial tension already
 * equilibrated. The drive target is unwrapped knob rotation, positive to
 * wind in, *not* post rotation, tension, or pitch.
 */
#include <math.h>
#include <string.h>

typedef struct {
    double dt, post_per_rad, inertia, drag, grip, torque_limit;
    double angle, speed, torque;
    double k, k_tail, preload, tail_preload, nut_ratio, axial_drag;
    double slip, tension, tail_tension, breaking_N;
    double extension, tail_extension, peak_load, fracture_energy;
    int broken; /* 0 intact, 1 speaking segment, 2 post side */
} Peg;

static inline void peg_init(Peg *p, double dt, double length, double t0,
                            double EA, double breaking_N) {
    memset(p, 0, sizeof(*p));
    p->dt = dt;
    p->post_per_rad = .003 / 16.; /* winding radius / gear ratio, m/rad */
    p->inertia = 5.e-6;           /* kg m^2 at the knob */
    p->drag = .008;               /* N m s/rad */
    p->grip = 3.;                 /* N m/rad, actuator compliance */
    p->torque_limit = .20;        /* N m */
    p->k = EA / length;
    p->k_tail = EA / .120;
    p->extension = p->preload = t0 / p->k;
    p->tail_extension = p->tail_preload = t0 / p->k_tail;
    p->nut_ratio = exp(.18 * .22); /* Coulomb coefficient times wrap, rad */
    p->axial_drag = .16;           /* N s/m across the combined taut span */
    p->breaking_N = breaking_N;
    p->peak_load = p->tension = p->tail_tension = t0;
}

static inline double peg_step(Peg *p, double knob_angle_rad,
                              double extra_length_m, double extra_velocity_mps) {
    /* A compliant position drive with limited torque. Integrate drag and
     * Coulomb friction implicitly. The self-locking gear can hold the post
     * at rest even in the absence of an applied knob torque. */
    double dt = p->dt, r = p->post_per_rad;
    double tau = p->grip * (knob_angle_rad - p->angle);
    double load = r * p->tail_tension;
    double hold = dt * (.003 + 1.12 * load);
    double momentum;
    p->torque = fmax(-p->torque_limit, fmin(p->torque_limit, tau));
    momentum = p->inertia * p->speed + dt * (p->torque - load);
    p->speed = (momentum > hold ? momentum - hold :
                momentum < -hold ? momentum + hold : 0.) /
               (p->inertia + dt * p->drag);
    p->angle += dt * p->speed;
    if (p->broken) return 0.;

    /* Positive slip transfers extension from the tail into the played
     * span. Sliding cannot change their total extension. Project the
     * sticking trial state onto 1/R <= T_tail/T <= R. In slack, project
     * both extensions onto the non-positive half-line instead. */
    double e0 = p->preload + extra_length_m;
    double et = p->tail_preload + r * p->angle;
    double total = e0 + et, k = p->k, h = p->k_tail, R = p->nut_ratio;
    double lo, hi;
    if (total > 0.) {
        lo = h * total / (h + R * k) - e0;
        hi = R * h * total / (k + R * h) - e0;
    } else {
        lo = et;
        hi = -e0;
    }
    if (p->slip < lo) p->slip = lo;
    if (p->slip > hi) p->slip = hi;
    p->extension = e0 + p->slip;
    p->tail_extension = et - p->slip;
    if (total <= 0.) {
        p->tension = p->tail_tension = 0.;
        return 0.;
    }
    double a = k * p->extension, b = h * p->tail_extension;
    /* The parallel axial dashpot dissipates power on the total length
     * rate, and cannot turn a slackening cable into a compression strut. */
    double visc = p->axial_drag * (extra_velocity_mps + r * p->speed);
    visc = fmax(-fmin(a, b), visc);
    p->tension = a + visc;
    p->tail_tension = b + visc;
    double peak = fmax(p->tension, p->tail_tension);
    p->peak_load = fmax(peak, p->peak_load);
    if (p->breaking_N > 0. && peak >= p->breaking_N) {
        /* Brittle loss of axial support. Record the released elastic
         * energy but do not synthesize a snap or restore the string. */
        p->broken = p->tension >= p->tail_tension ? 1 : 2;
        p->fracture_energy = .5 * (a * p->extension + b * p->tail_extension);
        p->tension = p->tail_tension = 0.;
    }
    return p->tension;
}

#endif
