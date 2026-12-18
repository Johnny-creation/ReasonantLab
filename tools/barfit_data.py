"""Read Stanciu et al., Appl. Sci. 12 (2022), 6275. CC BY 4.0.

The published graphs contain raster waveforms, not numerical audio.
Digitize a positive hammer pulse and the negative envelope only.
Use --fetch to obtain the open publisher XML and panels in .work/barfit.
"""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import urllib.request
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.work/barfit'
OUT = ROOT / 'runs/barfit'
URL = 'https://mdpi-res.com/d_attachment/applsci/applsci-12-06275/article_deploy/'
PREFIX = 'applsci-12-06275'
SOURCES = {
    'article.xml': 'b434df094f5dc4e237cb1a9cdcf52b5605cb9e265eb0b5fc783655c5192cd70b',
    'g005a.png': 'ab7e91ede6e7b217b1b6d264eda5f7556f20383482f35f4c520ef40cc990d24d',
    'g005b.png': '480af9b599e8b3a17aa5bd757c3a2f128ff52428bafe64927c86ecf3449eefe1',
    'g006.png': '24d3808d7d341c1dafbaa21d0a198642cecf9a8144d1266d595153e0f60ad148',
    'g007a.png': '3cf8f5b3b9adb3b6756fd83cae036114c2fa3df5a735420cc7cd9c351d573ea3',
    'g007b.png': '76e06233486c0f8d126bdeb0ec0b920f4f3ff972cacc455de8cb02067da74bca',
    'g008a.png': '1c4022fed51623715ce36d966a561d58e0a849d731e0bf637faf755ec3959e4d',
    'g008b.png': '66cbf8a1d4597ce79dfe814ad53ac9e8f912cccd08a0833b1219f969a72c8a19',
}
# Table 3 order T1A through T3C. Each right-hand plot of Figs 6-8:
# file suffix, x at 0/2 ms, ordinate at zero, pixels per N, top tick N.
PULSE = [
    ('006', 1971, 3399, 522.5, 43.4, 10),
    ('006', 1952, 3418, 1651, 67.05, 8),
    ('006', 1966, 3398, 2562, 43.7, 10),
    ('007a', 2422, 4176, 736, 160.2, 4),
    ('007b', 2171, 3760, 634, 90.6, 6),
    ('007b', 2180, 3764, 1674, 48.4, 10),
    ('008a', 2144, 3723, 569.5, 48.1, 10),
    ('008a', 2124, 3737, 1778, 92.2, 6),
    ('008b', 2429, 4230, 668.5, 55., 10),
]
# Fig. 5, x at onset, pixel/s, zero ordinate, bottom clipping row, pixel/Pa,
# printed exponential rate (1/s) and the labeled dominant peak (Hz).
RESPONSE = [
    ('005a', 261, 3580, 498, 827, 132.0, 10.309, 1649),
    ('005a', 281, 2453, 1394, 1727, 154.8, 9.0087, 1665),
    ('005a', 262, 2172, 2270, 2609, 134.0, 9.7275, 1634),
    ('005b', 272, 2614, 427, 721, 83., 10.632, 1876),
    ('005b', 260, 1686, 1197, 1506, 57., 9.5081, 1850),
    ('005b', 274, 3975, 2010, 2345, 51.7, 16.2703, 1877),
    ('005b', 236, 1907, 3063, 3366, 59.2, 7.5857, 1052),
    ('005b', 236, 1740, 3848, 4146, 128., 5.5211, 1052),
    ('005b', 245, 2900, 4637, 4949, 115.8, 12.9946, 1052),
]


def check_sources(fetch=False):
    for name, digest in SOURCES.items():
        f = WORK / name
        if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == digest:
            continue
        if not fetch:
            raise ValueError(f'Missing or changed source {name}, see --fetch')
        path = PREFIX + '.xml' if name == 'article.xml' else 'html/images/' + PREFIX + '-' + name
        with urllib.request.urlopen(URL + path, timeout=120) as stream:
            data = stream.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Publisher changed {path}, verify axes before processing')
        WORK.mkdir(exist_ok=True, parents=True)
        f.write_bytes(data)


def table(tree, index):
    name = f'{PREFIX}-t{index:03d}'
    group = tree.find(f".//table-wrap[@id='{name}']/table/tbody")
    return [[''.join(td.itertext()).strip() for td in row] for row in group.findall('tr')]


@lru_cache(maxsize=1)
def graph(suffix):
    with Image.open(WORK / f'g{suffix}.png') as src:
        return np.asarray(src.convert('RGB'))


def pulse(i, threshold=8):
    suffix, left, right, zero, scale, high = PULSE[i]
    center = (left + right) // 2
    start = round(zero - high * scale)
    a = graph(suffix)[start:int(zero)+50, center-100:center+100].astype(int)
    # Column-wise centroid of the blue ink, rejecting the gray grid and text.
    weight = np.maximum(a[:, :, 2] - a[:, :, 0] - threshold, 0)
    mass = weight.sum(axis=0)
    valid = mass > 0
    if valid.sum() < 185:
        raise ValueError('Too few valid blue curve columns')
    px = np.flatnonzero(valid)
    trace = (weight[:, valid].T @ np.arange(len(a))) / mass[valid]
    baseline = np.median(trace[(px < 20) | (px >= 180)])
    force = np.interp(np.arange(200), px, (baseline - trace) / scale)
    seconds = (np.arange(200) - np.argmax(force)) * (.002 / (right - left))
    return seconds, force


def envelope(i, threshold=35):
    suffix, start, rate, zero, bottom, scale, _, _ = RESPONSE[i]
    a = graph(suffix)[zero:bottom, start:start+int(.225*rate)].astype(int)
    # Downward excursion from rest avoids the legend and fitted upper curve.
    rows, cols = np.nonzero(a[:, :, 2] - a[:, :, 0] > threshold)
    bins = np.floor(cols * 50 / rate).astype(int)
    if not all(np.any(bins == b) for b in range(1, 11)):
        raise ValueError('Missing pressure plot pixels')
    return np.array([rows[bins == b].max()/scale for b in range(1, 11)])


def export():
    tree = ET.parse(WORK/'article.xml')
    items = {}
    for (name, *g), (label, e, rho, nu, metal) in zip(table(tree, 1), table(tree, 2)):
        assert name == label and metal == g[-1]
        items[name] = dict(sides_mm=list(map(float, g[:3])), diameter_mm=float(g[3]),
                           mass_g=float(g[4]), density_table1=float(g[5]), metal=metal,
                           density_kg_m3=float(rho.replace(',', '')), poisson=float(nu),
                           young_MPa=float(e.replace(',', '')))
    rows = {}
    for i, record in enumerate(table(tree, 3)):
        sample = f'T{1+i//3}'
        side = 'ABC'[i%3]
        assert record[-6] == side and (i%3 or record[0] == sample)
        f = [float(x) if x != '-' else None for x in record[-5:]]
        _, _, _, _, _, _, decay, dominant = RESPONSE[i]
        t, force = pulse(i)
        altered = pulse(i, 16)[1]
        pressure = envelope(i)
        # Printed Fig. 5 peak magnitudes, arbitrary units. Only training
        # specimens are used for the exploratory microphone position estimate.
        band_max = {'T1A':[720.9, 228.8], 'T2A':[2117., 908.6]}.get(sample+side)
        rows[sample+side] = dict(table3_Hz=f, fig5_rate_per_s=decay, fig5_dominant_Hz=dominant,
            training_fig5_band_max=band_max,
            negative_peak_Pa=np.round(pressure, 5).tolist(),
            peak_Pa_max_threshold_delta=round(float(abs(pressure-envelope(i, 60)).max()), 5),
            pulse_step_us=round(float((t[1]-t[0])*1e6), 8),
            force_N=np.round(force, 5).tolist(),
            force_max_threshold_delta_N=round(float(abs(altered-force).max()), 5))
    measured = dict(doi='10.3390/app12126275', source='Stanciu et al., Applied Sciences 12 (2022), 6275',
                    license='CC BY 4.0 https://creativecommons.org/licenses/by/4.0/',
                    changes='Tables 1-3, Fig. 5 labels and digitized blue traces in Figs. 5-8',
                    source_sha256=SOURCES, specimens=items, impacts=rows)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'measured.json').write_text(json.dumps(measured, allow_nan=False, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fetch', action='store_true')
    check_sources(p.parse_args().fetch)
    export()
