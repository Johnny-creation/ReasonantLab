"""Rebuild or verify the six one-parameter comparisons in the project gallery.

Run from the source checkout with Python, NumPy and SciPy. Each mono recording
uses the solver output directly at the same fixed PCM gain. No per-file scaling.
"""
from pathlib import Path
import argparse
import hashlib
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from resonantlab import guitar, meter, triangle

RATE, SECONDS = 48000, 2.0
REPORT = ROOT / 'reports/parameter-demos.json'
AUDIO = ROOT / 'docs/media/ab'
STRING = dict(force=0.75, position=0.22, tension=82.0)
BAR = dict(speed=0.80, position=0.17, loss=1.0, length=0.18)
# One argument changes between A and B, all other solver defaults are fixed.
PAIRS = [
    ('force', '拨弦力度', 'Pluck force', guitar, 'force', (0.30, 1.10), '.2f', ' N'),
    ('pluck', '拨弦位置', 'Pluck point', guitar, 'position', (0.12, 0.50), '.0%', ''),
    ('tension', '琴弦张力', 'String tension', guitar, 'tension', (82., 118.), '.0f', ' N'),
    ('speed', '击槌速度', 'Striker speed', triangle, 'speed', (0.45, 0.90), '.2f', ' m/s'),
    ('strike', '敲击位置', 'Strike point', triangle, 'position', (0.10, 0.50), '.0%', ''),
    ('damping', '振动阻尼', 'Damping', triangle, 'loss', (0.75, 3.), '.2f', '×'),
]


def make_take(engine, controls, name, check_only):
    path = AUDIO / f'{name}.wav'
    if not check_only:
        take = engine.simulate(duration=SECONDS, **controls)
        if take['sample_rate'] != RATE or not np.any(take['force']):
            raise ValueError(f'{name}: invalid sample rate or no excitation')
        if engine is triangle and abs(take['meta']['energy_ratio'] - 1.) > 2e-5:
            raise ValueError(f'{name}: impact outside reference energy tolerance')
        meter.write(path, take['audio'], RATE)
    fs, samples = meter.read(path)
    if fs != RATE or samples.shape != (int(SECONDS * RATE),) or not 0 < np.max(abs(samples)) < 1:
        raise ValueError(f'{name}: invalid, silent or clipped recording')
    metrics = meter.measure(path, 'guitar' if engine is guitar else 'triangle')
    return {
        'wav': path.relative_to(ROOT).as_posix(),
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'metrics': metrics,
    }


def build(check_only):
    report = {
        'rate': RATE,
        'duration_s': SECONDS,
        'format': 'mono PCM32, fixed unity gain',
        'measurement': 'resonantlab/meter.py, measure() on each exported WAV',
        'positions': {
            'guitar': 'Fraction of string length from saddle to nut',
            'triangle': 'Fraction of arc length from the first free end',
        },
        'loss': 'Multiplier on modal decay rates after contact',
        'pairs': [],
    }
    for key, zh, en, engine, parameter, values, fmt, unit in PAIRS:
        fixed = (STRING if engine is guitar else BAR).copy()
        del fixed[parameter]
        pair = dict(id=key, zh=zh, en=en, solver=engine.__name__, parameter=parameter, fixed=fixed)
        for side, value in zip('ab', values):
            take = make_take(engine, {**fixed, parameter: value}, f'{key}-{side}', check_only)
            pair[side] = dict(label=format(value, fmt) + unit, value=value, **take)
        a, b = pair['a'], pair['b']
        if a['sha256'] == b['sha256']:
            raise ValueError(f'{key}: identical A and B')
        pair['delta_b_minus_a'] = {metric: b['metrics'][metric] - a['metrics'][metric]
                                   for metric in a['metrics']}
        report['pairs'].append(pair)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true', help='Re-measure the saved WAVs and verify their hashes')
    check = parser.parse_args().check_only
    if not check:
        AUDIO.mkdir(parents=True, exist_ok=True)
    report = build(check)
    if check:
        saved = json.loads(REPORT.read_text(encoding='utf-8'))
        for current, previous in zip(report['pairs'], saved['pairs']):
            for group in ('a', 'b', 'delta_b_minus_a'):
                now, then = current[group], previous[group]
                if group != 'delta_b_minus_a':
                    now, then = now['metrics'], then['metrics']
                for field, value in now.items():
                    if not np.isclose(value, then[field], rtol=1e-7, atol=1e-7):
                        raise ValueError(f"{current['id']} {group}: changed {field}")
                    then[field] = value
        if report != saved:
            raise ValueError('Gallery controls, WAV hashes or metadata differ from the saved report')
    else:
        REPORT.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + '\n', encoding='utf-8')
    for pair in report['pairs']:
        d = pair['delta_b_minus_a']
        print(f"{pair['id']:8}  ΔRMS {d['rms_dbfs']:+6.2f} dB  "
              f"Δcentroid {d['centroid_hz']:+9.2f} Hz  Δdecay {d['decay_db']:+6.2f} dB")


if __name__ == '__main__':
    main()
