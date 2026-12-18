"""Fit two material corrections, two loss factors and a common hammer mass.

The T1A and T2A observations alone are passed to fit(). All nine observations
are scored after that decision. No WAV or force trace enters the forward solve.
"""
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.io import wavfile
from scipy.optimize import least_squares, minimize_scalar
from scipy.signal import find_peaks

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from resonantlab import barfit as bf, ringing

OUT = ROOT/'runs/barfit'
TRAIN = ('T1A', 'T2A')
# Match Table 3's visible peaks to the modal families described by the
# authors' independent solid FEA (Figs 9-13). No nearest-frequency relabeling.
# 1 denotes the lowest in-plane pair member, ranks 4-8 count all elastic modes.
FAMILIES = {'T1':(1, 5, 7, None, 8), 'T2':(1, 4, 5, 7, 8),
            'T3':(1, 5, 6, 8, None)}  # T3's f4 and fAmax duplicate one peak.


def measured():
    return json.loads((OUT/'measured.json').read_text())


def observation(item):
    f = np.array(item['force_N'])
    dt = item['pulse_step_us']*1.e-6
    t = (np.arange(len(f))-f.argmax())*dt
    pos = f.argmax()
    if not (np.any(f[:pos] <= 0.) and np.any(f[pos:] <= 0.)):
        raise ValueError('digitized pulse missing a baseline crossing')
    left = np.flatnonzero(f[:pos] <= 0.)[-1]+1
    right = np.flatnonzero(f[pos:] <= 0.)[0]+pos
    return t, f, float(f[left:right].sum()*dt)


def conditioned_hit(model, side, impulse):
    # Only the scalar integral of the impact is available at inference.
    # Adjust approach speed, never shape, peak value or contact duration.
    speed = .5*impulse/model.params[1]
    for _ in range(12):
        state = model.impact(side, speed)
        ratio = impulse/(state['force'].sum()*state['dt'])
        if abs(ratio-1.) < 1.e-6:
            state['speed'] = float(speed)
            return state
        speed *= ratio
    raise ArithmeticError('impact impulse inversion failed')


def pressure_peaks(y):
    # Fig. 5 impulse onset to onset+0.22 s, excluding the first 20 ms.
    # Offset by the first propagation lag before calling this function.
    block = ringing.FS//50
    return -y[block:11*block].reshape(10, block).min(axis=1)


def log_slope(y):
    return float(-np.polyfit(.02*np.arange(len(y)), np.log(y), 1)[0])


def families(model):
    out = (np.sum(model.phi[:, 1, :]**2, axis=0) /
           np.sum(model.phi**2, axis=(0, 1)))
    pair = 6+np.argmin(out[6:8])
    return {j: int(pair) if j == 1 else j+5 for j in range(1, 10) if j != 2}


def modal_freq(model, family):
    return float(model.omega[families(model)[family]]/(2*np.pi))


def fit(training, elements=144):
    if set(training) != set(TRAIN):
        raise ValueError('calibration accepts T1A and T2A only')
    corrected, bars = {}, {}
    for name in TRAIN:
        sample = name[:2]
        peaks = dict(zip(FAMILIES[sample], training[name]['table3_Hz']))
        bar = bf.create(sample, elements=elements)
        # Two in-plane peaks constrain a common equivalent rigidity multiplier.
        # f scales as sqrt(EI). Re-solve to retain the support perturbation.
        ratio = np.exp(np.mean([2*np.log(peaks[j]/modal_freq(bar, j)) for j in (1, 5)]))
        p = bf.Parameters(rigidity_ratio=float(ratio))
        bars[name] = bf.create(sample, p, elements=elements)
        corrected[name] = p

    def width_error(mass):
        error = []
        for name in TRAIN:
            model = bars[name]
            model.params[1] = mass
            _, f, impulse = observation(training[name])
            sim = conditioned_hit(model, 'A', impulse)
            error.append(np.log(sim['force'].max()/f.max())**2)
        return np.mean(error)

    result = minimize_scalar(width_error, bounds=(.0004, .006), method='bounded',
                             options={'xatol':1.e-9})
    if not result.success:
        raise ArithmeticError(result.message)
    final = {}
    for name in TRAIN:
        model = bars[name]
        p = replace(corrected[name], hammer_mass=float(result.x))
        model.params[1] = p.hammer_mass
        target = training[name]['fig5_rate_per_s']
        _, _, impulse = observation(training[name])
        state = conditioned_hit(model, 'A', impulse)
        strap = model.decay - .5*p.loss_factor*model.omega

        def slope_error(eta):
            model.decay = strap + .5*eta*model.omega
            audio = model.ringdown(state, .24)[model.lo:]
            return (log_slope(pressure_peaks(audio))-target)**2

        # Contact duration is far below the shortest envelope plot bin.
        opt = minimize_scalar(slope_error, bounds=(.00005, .005), method='bounded',
                              options={'xatol':1.e-8})
        if not opt.success:
            raise ArithmeticError(opt.message)
        final[model.sample.material] = replace(p, loss_factor=float(opt.x))
    return final


def compare_pulse(state, item):
    t, f, impulse = observation(item)
    force = state['force']
    z = (np.arange(len(force)) - force.argmax())*state['dt']
    envelope = np.interp(t, z, force, left=0., right=0.)
    ids = np.abs(t) <= 80e-6
    x, y = f[ids], envelope[ids]

    def fwhm(a, step):
        return float((a >= .5*a.max()).sum()*step*1.e6)

    return dict(impulse_mNs=impulse*1000, approach_m_s=state['speed'],
                impulse_relative_error=float(force.sum()*state['dt']/impulse-1.),
                peak_observed_N=float(f.max()), peak_predicted_N=float(force.max()),
                peak_error_pct=float(100*(force.max()/f.max()-1.)),
                fwhm_observed_us=fwhm(f, item['pulse_step_us']*1.e-6),
                fwhm_predicted_us=fwhm(force, state['dt']),
                force_relative_l2=float(np.linalg.norm(y-x)/np.linalg.norm(x)),
                force_cosine=float(x@y/(np.linalg.norm(x)*np.linalg.norm(y))))


def spectrum(audio):
    # Use free acoustic signal alone, no target peak in peak picking.
    data = audio[:round(.35*ringing.FS)]
    response = np.abs(np.fft.rfft(data*np.hanning(len(data)), 2**18))
    hz = np.fft.rfftfreq(2**18, 1/ringing.FS)
    sel = find_peaks(response, distance=45, height=1.e-6*response.max())[0]
    selected = sel[(hz[sel] >= 60.) & (hz[sel] <= 5000.)]
    selected = selected[np.argsort(response[selected])[::-1]]
    return hz[selected], 20*np.log10(response[selected]/response[selected[0]])


def evaluate(name, item, model, baseline):
    sample, side = name[:2], name[-1]
    _, _, impulse = observation(item)
    state = conditioned_hit(model, side, impulse)
    audio = model.ringdown(state)
    hz, levels = spectrum(audio[model.lo:])
    env = pressure_peaks(audio[model.lo:])
    target = np.array(item['negative_peak_Pa'])
    err_db = 20*np.log10((env/env[0])/(target/target[0]))
    measured_peak = item['table3_Hz'][-1]
    row = dict(train=name in TRAIN, pulse=compare_pulse(state, item),
               dominant_observed_Hz=measured_peak, dominant_predicted_Hz=float(hz[0]),
               dominant_error_pct=float(100*(hz[0]/measured_peak-1.)),
               strongest_Hz=hz[:8].tolist(), relative_dB=levels[:8].tolist(),
               decay_observed_per_s=item['fig5_rate_per_s'],
               decay_digitized_per_s=log_slope(target), decay_predicted_per_s=log_slope(env),
               predicted_negative_peak_Pa_proxy=env.tolist(),
               envelope_rmse_dB=float(np.sqrt(np.mean(err_db**2))), modes=[])
    for rank, value in zip(FAMILIES[sample], item['table3_Hz']):
        if rank is None or value is None:
            continue
        f1 = modal_freq(model, rank)
        f0 = modal_freq(baseline, rank)
        active = levels >= -40.
        near = int(np.argmin(np.abs(hz[active]-value)))
        readback = float(hz[active][near])
        row['modes'].append(dict(rank=rank, train=name in TRAIN and rank in (1, 5),
            observed_Hz=value, nominal_Hz=f0, corrected_Hz=f1,
            nominal_error_pct=100*(f0/value-1.), corrected_error_pct=100*(f1/value-1.),
            detectable_peak_Hz=readback, detectable_peak_error_pct=100*(readback/value-1.)))
    return row, audio


def transfer(model, item):
    """Approximate heights of isolated resonance lines, for fast pose search.
    The reported peaks are picked again from the time-domain microphone trace.
    """
    state = conditioned_hit(model, 'A', observation(item)[2])
    i = np.flatnonzero((model.omega > 60*2*np.pi) & (model.omega < 5000*2*np.pi))
    a, w = model.decay[i], model.omega[i]
    wd = np.sqrt(w*w-a*a)
    fs = ringing.FS
    u = np.exp((-a+1j*wd)/fs)
    v = state['v'][i]+1j*(state['q'][i]*w*w+a*state['v'][i])/wd
    n = int(fs*.35)
    t = np.arange(n)[:, None]/fs
    weight = np.abs(v*(u-1)*fs)*(np.hanning(n) @ np.exp(-a*t))
    f = w/(2*np.pi)
    lower = (f > 1200) & (f < 2250)
    upper = (f > 2500) & (f < 4500)

    def band_ratio(mic):
        _, _, h = ringing.radiation(model.nodes, model.phi, model.diameter, np.asarray(mic))
        amp = weight*abs(np.sum(h[:, i]*u**(-np.arange(len(h))[:, None]), axis=0))
        return 20*np.log10(amp[upper].max()/amp[lower].max())
    return band_ratio


def estimate_mic(training, params):
    if set(training) != set(TRAIN):
        raise ValueError('use training records only')
    estimates, target = [], []
    for name in TRAIN:
        s = name[:2]
        model = bf.create(s, params[bf.SPECIMENS[s].material])
        estimates.append(transfer(model, training[name]))
        low, high = training[name]['training_fig5_band_max']
        target.append(20*np.log10(high/low))

    def residual(x):
        calc = np.array([est(x) for est in estimates])
        # Two relative magnitudes cannot identify three coordinates uniquely.
        return np.r_[calc-target, (x-[.17, .055, .052])/.05]

    grid = [np.array([x, y, z]) for x in np.linspace(.11, .28, 5)
            for y in np.linspace(0., .19, 5) for z in np.linspace(-.075, .14, 7)]
    start = min(grid, key=lambda x: np.linalg.norm(residual(x)))
    result = least_squares(residual, start, bounds=([.095, -.01, -.1], [.35, .25, .2]))
    if not result.success:
        raise ArithmeticError(result.message)
    return result.x


def aggregate(records, names):
    tests = [records[k] for k in names]
    modes = [m for row in tests for m in row['modes'] if not m['train']]

    def mae(values):
        return float(np.mean(np.abs(values)))

    return dict(cases=names, modal_count=len(modes),
        modal_nominal_mape_pct=mae([m['nominal_error_pct'] for m in modes]),
        modal_mape_pct=mae([m['corrected_error_pct'] for m in modes]),
        modal_max_abs_pct=max(abs(m['corrected_error_pct']) for m in modes),
        visible_at_minus40dB_within_3pct=sum(abs(m['detectable_peak_error_pct'])<=3 for m in modes),
        dominant_within_3pct=sum(abs(r['dominant_error_pct']) <= 3 for r in tests),
        dominant_mape_pct=mae([r['dominant_error_pct'] for r in tests]),
        peak_force_mape_pct=mae([r['pulse']['peak_error_pct'] for r in tests]),
        force_cosine_mean=mae([r['pulse']['force_cosine'] for r in tests]),
        force_l2_relative_mean=mae([r['pulse']['force_relative_l2'] for r in tests]),
        pressure_envelope_mean_rmse_dB=mae([r['envelope_rmse_dB'] for r in tests]),
        decay_MAE_per_s=mae([r['decay_predicted_per_s']-r['decay_observed_per_s'] for r in tests]))


def check_mesh(kind, params):
    model = bf.create(kind, params)
    fine = bf.create(kind, params, elements=216)
    fast = bf.create(kind, params, substeps=48)
    rank = [1, 4, 5, 6, 7, 8]
    err = [abs(modal_freq(model, j)/modal_freq(fine, j)-1) for j in rank]
    a, b = [m.impact('A', .06) for m in (model, fast)]
    return dict(mode_max_delta_pct=100*max(err),
                pulse_max_delta_pct=100*abs(float(a['force'].max()/b['force'].max())-1),
                impulse_delta_pct=100*abs(float((a['dt']*a['force'].sum())/(b['dt']*b['force'].sum()))-1))


def run():
    d = measured()
    obs = d['impacts']
    subset = {k:obs[k] for k in TRAIN}
    params = fit(subset)
    mic = estimate_mic(subset, params)
    output = dict(source=d['doi'], train=list(TRAIN), parameters={k:asdict(v) for k,v in params.items()},
                  mic_exploratory_m=mic.tolist(), hashes={}, structural={}, comparisons={})
    for filename in ('resonantlab/barfit.py', 'resonantlab/ringing.py', 'resonantlab/ringing.c',
                     'resonantlab/triangle.py', 'tools/barfit_data.py', 'tools/barfit_study.py',
                     'runs/barfit/measured.json'):
        output['hashes'][filename] = hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()
    for sample, spec in bf.SPECIMENS.items():
        p = params[spec.material]
        m = bf.create(sample, p)
        output['structural'][sample] = dict(stock_mm=1000*spec.stock, fillet_mm=1000*spec.bend,
            hook_arc=spec.hook, straight_mm=[1000*x for x in spec.lengths[::2]],
            elastic_Hz=(m.omega[6:15]/(2*np.pi)).tolist(),
            out_of_plane_fraction=(np.sum(m.phi[:,1,6:15]**2, axis=0) /
                np.sum(m.phi[:,:,6:15]**2, axis=(0,1))).tolist(),
            refinement=check_mesh(sample, p))
    simulated = {}
    for label, pos in [('nominal', [.17, .055, .052]), ('exploratory', mic)]:
        records = {}
        for name, item in obs.items():
            sample = name[:2]
            model = bf.create(sample, params[bf.SPECIMENS[sample].material], mic=pos)
            row, audio = evaluate(name, item, model, bf.create(sample))
            records[name] = row
            simulated[label+'_'+name] = audio
            if label == 'nominal':
                state = conditioned_hit(model, name[-1], observation(item)[2])
                simulated['force_N_'+name] = state['force']
                simulated['force_dt_s'] = state['dt']
        stats = dict(held_out=[k for k in obs if k not in TRAIN],
                     other_sides=['T1B', 'T1C', 'T2B', 'T2C'], larger=['T3A', 'T3B', 'T3C'])
        scores = {k:aggregate(records, group) for k,group in stats.items()}
        output['comparisons'][label] = dict(rows=records, scores=scores)
        print(label, json.dumps(scores, indent=2))
    # One gain across all cases and both microphone positions. Ringdowns only.
    simulated['audio_Hz'] = ringing.FS
    np.savez_compressed(OUT/'prediction.npz', **simulated)
    clips = [np.concatenate([simulated[label+'_'+key] for key in obs])
             for label in ('nominal','exploratory')]
    stereo = np.column_stack(clips)
    output['listen_gain'] = .8/float(abs(stereo).max())
    wavfile.write(OUT/'ringdowns.wav', ringing.FS, np.rint(32767*stereo*output['listen_gain']).astype('<i2'))
    (OUT/'study.json').write_text(json.dumps(output, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    run()
