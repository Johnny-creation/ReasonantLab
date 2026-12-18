"""Rebuild the two homepage charts from the fixed-gain single-string trials."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from resonantlab import meter


def traces(pair):
    data = []
    for side in ('a', 'b'):
        take = pair[side]
        path = ROOT / take['wav']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == take['sha256']
        rate, signal = meter.read(path)
        if pair['id'] == 'force':
            data.append(abs(signal).reshape(120, -1).max(axis=1))
        elif pair['id'] == 'tension':
            # Use the same 1.5 s window and the same frequency axis for both trials.
            f, m = meter.spectrum(signal[rate//4:rate*7//4], rate)
            bins = np.linspace(230, 410, 121)
            data.append(np.array([m[(f >= l) & (f < r)].max() for l, r in zip(bins, bins[1:])]))
        else:
            f, m = meter.spectrum(signal[rate//4:rate*7//4], rate)
            h = take['metrics']['tracked_hz']
            data.append(np.array([m[abs(f - n*h) < .01*n*h].max() for n in range(1, 9)]))
    peaks = np.array(data)
    return peaks / (peaks.max() if pair['id'] == 'force' else peaks.max(axis=1, keepdims=True))


def draw(en, compact=False):
    pairs = {p['id']: p for p in json.loads((ROOT/'reports/parameter-demos.json').read_text())['pairs']}
    buf = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 248" width="1080" height="248" font-family="Arial, sans-serif">',
           '<rect width="1080" height="248" rx="13" fill="#211e1c"/>']

    if compact:
        buf[0] = buf[0].replace('248', '440')
        buf[1] = buf[1].replace('248', '440')

    def label(x, y, text, size, color='#fff4e1', end=False):
        anchor = 'end' if end else 'start'
        if compact:
            anchor, x = 'middle', (x // 360) * 360 + 180
            size = {41: 39, 73: 34, 218: 32, 259: 35}[y]
            y = {41: 62, 73: 116, 218: 345, 259: 400}[y]
        buf.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}">{text}</text>')

    for i, key in enumerate(['force', 'tension', 'pluck']):
        pair = pairs[key]
        x = i * 360 + 24
        if i:
            divider = 392 if compact else 200
            buf.append(f'<path d="M{x-24} 24v{divider}" stroke="#51443b"/>')
        title = ['Pluck force', 'String tension', 'Pluck position'] if en else ['拨弦力度', '琴弦张力', '拨弦位置']
        result = ['RMS level', 'Pitch', '2nd harmonic / 1st'] if en else ['信号电平', '基频', '第二谐波 / 基频']
        label(x, 41, title[i], 23)
        label(x, 73, pair['a']['label']+' → '+pair['b']['label'], 21, '#dfc8af')
        if compact:
            buf.append('<g transform="translate(0 7) scale(1 1.6)">')
        for j, a in enumerate(traces(pair)):
            y = 128 + j*45
            color = ['#a89c91', '#ffc27f'][j]
            buf.append(f'<path d="M{x} {y}h310" stroke="#51443b"/>')
            w = 310 / len(a)
            for k, v in enumerate(a):
                height = v*34
                if key == 'force':
                    top = y-18-height/2
                else:
                    top = y-height
                buf.append(f'<rect x="{x+k*w+1:.1f}" y="{top:.1f}" width="{w*.78:.1f}" height="{height:.2f}" fill="{color}"/>')
        if compact:
            buf.append('</g>')
        a, b = [pair[s]['metrics'] for s in 'ab']
        value = [f"+{b['rms_dbfs']-a['rms_dbfs']:.1f} dB", f"{a['tracked_hz']:.0f} → {b['tracked_hz']:.0f} Hz",
                 f"{a['h2_h1_db']:+.1f} → {b['h2_h1_db']:.1f} dB"][i]
        if compact and i == 2:
            value = f"{a['h2_h1_db']:+.0f} → {b['h2_h1_db']:.0f} dB"
        label(x, 218, result[i], 18)
        label(x+310, 259 if compact else 218, value.replace('-', '−'), 21, '#ffc27f', True)
    return '\n'.join([*buf, '</svg>', ''])


if __name__ == '__main__':
    for lang in ['zh', 'en']:
        for compact in (False, True):
            suffix = '-small' if compact else ''
            path = ROOT / f'docs/media/response-{lang}{suffix}.svg'
            path.write_text(draw(lang == 'en', compact), encoding='utf-8')
