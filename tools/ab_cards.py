"""Build linked A/B waveforms from the measured WAVs in reports/parameter-demos.json.

Run after tools/parameter_demos.py. The SVG buttons link straight to the WAVs so
the README works without a web app. Print one localized block or write both into
an existing scratch directory with --snippets DIR.
"""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs/media/ab"


def envelopes(report, pair):
    """Take signed extrema in 60 consecutive bins, with one scale per pair."""
    bins = []
    for side in ("a", "b"):
        take = pair[side]
        wav = ROOT / take["wav"]
        if sha256(wav.read_bytes()).hexdigest() != take["sha256"]:
            raise ValueError(f"Source mismatch for {wav.name}")
        rate, samples = wavfile.read(wav)
        if (rate != report["rate"] or samples.ndim != 1 or
                len(samples) != round(rate * report["duration_s"])):
            raise ValueError(f"Wrong format for {wav.name}")
        bins.append(samples.reshape(60, -1).astype(float))
    scale = np.max(np.abs(bins))
    if not scale > 0:
        raise ValueError(f"No sound in {pair['id']}")
    return [(b.min(1) / scale, b.max(1) / scale) for b in bins]


def button(side, waveform, title, value):
    upper = side == "a"
    h, mid = (112, 80) if upper else (70, 31)
    color = "#f5bf80" if upper else "#f5ddbb"
    bg = "M0 112V12Q0 0 12 0H348Q360 0 360 12V112Z" if upper else (
        "M0 0H360V58Q360 70 348 70H12Q0 70 0 58Z")
    lo, hi = waveform
    bars = "".join(f"M{89+i*2.6:.1f} {-y*21:.2f}V{-x*21:.2f}"
                   for i, (x, y) in enumerate(zip(lo, hi)))
    heading = (f'<text x="20" y="37" class="heading" fill="#fff6e8" font-size="22" font-weight="600">'
               f'{escape(title)}</text>') if upper else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 {h}" width="360" height="{h}" role="img">
<title>{escape(title)} · {side.upper()} · {escape(value)}</title>
<style>
@media (max-width:190px) {{
  .heading {{font-size:31px}}
  .letter {{font-size:23px;transform:translateY(2px)}}
  .bars {{transform:translateX(32px) scaleX(.64)}}
  .value {{font-size:32px;transform:translateY(4px)}}
}}
</style>
<path d="{bg}" fill="#211d1b"/>
<g font-family="Arial, PingFang SC, Microsoft YaHei, sans-serif">
{heading}
<g transform="translate(0 {mid})">
<circle cx="37" r="17.5" fill="{color}"/>
<path d="M33 -7.1L44.7 0 33 7.1Z" fill="#211d1b" stroke="#211d1b" stroke-linejoin="round" stroke-width="1.5"/>
<text class="letter" x="69" y="6" fill="{color}" font-size="16" text-anchor="middle" font-weight="600">{side.upper()}</text>
<g class="bars"><path d="M88 0H244" fill="none" stroke="#78654e"/>
<path d="{bars}" stroke="{color}" stroke-width="1.9" stroke-linecap="round"/></g>
<text class="value" x="340" y="6.5" font-size="19" text-anchor="end" fill="#fff6e8">{escape(value)}</text>
</g></g>
</svg>
"""


def render(report, lang):
    rows = []
    for pair in report["pairs"]:
        row = {}
        for side, env in zip(("a", "b"), envelopes(report, pair)):
            take = pair[side]
            title, value = pair[lang], take["label"]
            suffix = f"-{lang}" if side == "a" else ""
            image = MEDIA / f"{pair['id']}-{side}{suffix}.svg"
            image.write_text(button(side, env, title if side == "a" else pair["en"], value), encoding="utf-8")
            alt = escape(f"{title} · {side.upper()} · {value}")
            row[side] = (f'<a href="{escape(take["wav"])}"><img width="32%" '
                         f'src="{image.relative_to(ROOT).as_posix()}" alt="{alt}"></a>')
        rows.append(row)
    blocks = []
    for i in range(0, len(rows), 3):
        lines = ["\n".join(row[key] for row in rows[i:i+3]) for key in ("a", "b")]
        blocks.append('<p align="center">\n' + "<br>\n".join(lines) + "\n</p>")
    return "\n\n".join(blocks) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snippets", type=Path, help="Write ab-zh.md and ab-en.md here")
    parser.add_argument("--lang", default="zh", choices=("zh", "en"))
    args = parser.parse_args()
    report = json.loads((ROOT / "reports/parameter-demos.json").read_text(encoding="utf-8"))
    if args.snippets:
        for lang in ("zh", "en"):
            (args.snippets / f"ab-{lang}.md").write_text(render(report, lang), encoding="utf-8")
    else:
        print(render(report, args.lang), end="")


if __name__ == "__main__":
    main()
