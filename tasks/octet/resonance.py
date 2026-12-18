"""Compare blind peak estimates on displacement and whole instrument stems.

A local peak is not necessarily the fundamental. Both mechanical analyses use
the same displacement and search band, with no target pitch in peak selection.
Analysis windows never modify the audio. The original Hann results remain in
cases, median_absolute_cents, rows[].cents and rows[].match.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
from scipy.signal.windows import blackmanharris

ROOT = Path(__file__).resolve().parents[2]
NFFT = 8192
FLOOR_HZ = 65
TOLERANCE_CENTS = 30


def _estimate(signal, rate, window):
    if window == "hann":
        taper = np.hanning(len(signal))
    elif window == "blackmanharris":
        taper = blackmanharris(len(signal), sym=True)
    else:
        raise ValueError(f"Unknown analysis window {window}")
    mag = np.abs(np.fft.rfft((signal - signal.mean()) * taper, NFFT))
    strongest = int(mag.argmax())
    broadband_hz = strongest * rate / NFFT if mag[strongest] else None
    maxima = np.flatnonzero((mag[1:-1] > mag[:-2]) & (mag[1:-1] > mag[2:])) + 1
    candidates = maxima[maxima > FLOOR_HZ * NFFT / rate]
    if not candidates.size:
        return None, broadband_hz
    k = candidates[mag[candidates].argmax()]
    # Three-bin parabolic interpolation of log magnitude, as in the Hann audit.
    a, b, c = np.log(mag[k-1:k+2] + 1e-38)
    shift = 0.5 * (a-c) / (a-2*b+c) if a-2*b+c else 0.0
    return float((k + shift) * rate / NFFT), broadband_hz


def measure(signal, rate, window="hann"):
    return _estimate(signal, rate, window)[0]


def _cents(hz, reference):
    return float(1200 * np.log2(hz / reference)) if hz is not None else None


def _passes(cents):
    return cents is not None and abs(cents) <= TOLERANCE_CENTS


def _case(internal, audible):
    if _passes(internal):
        return "both" if audible else "mechanical_only"
    return "stem_only" if audible else "neither"


def _median(errors):
    absolute = [abs(x) for x in errors if x is not None]
    return float(np.median(absolute)) if absolute else None


def _verify_audio(stem, trace_sha, notes, offset, rows):
    from tasks.octet.strikes import peaks
    from tasks.octet.verifier import digest

    if digest(stem) != trace_sha:
        raise ValueError(f"Wrong instrument stem {stem.name}")
    x = np.load(stem, allow_pickle=False, mmap_mode="r")
    if x.shape != (194 * 48000,) or not np.isfinite(x).all():
        raise ValueError("Invalid audio trace")
    actual = peaks(x, notes, offset)["rows"]
    for observed, logged in zip(actual, rows, strict=True):
        if (observed.get("reason") != logged.get("reason") or
                observed.get("event") != logged.get("event") or
                any(not np.isclose(observed.get(k, 0), logged.get(k, 0),
                                   rtol=1e-8, atol=1e-6)
                    for k in ("peak_hz", "cents"))):
            raise ValueError(f"Stale audio peak at event {observed['event']}")


def compare(folder, seat, offset, traces=None):
    from tasks.octet.verifier import read

    hit = read(folder / (seat + ".verified.json"))
    notes = hit["notes"]
    audio = read(folder / "strikes.json")[seat]["rows"]
    stem = read(folder / "mix.json")["stems"][seat]
    with np.load(folder / (seat + ".vibration.npz"), allow_pickle=False) as state:
        rate = int(state["rate"])
        x = state["traces"]
        trace_sha = str(state["audio_sha"])
    if trace_sha != stem["audio_sha256"] or hit["source_hash"] != stem["readback_sha256"]:
        raise ValueError("Mismatched stem or robot readback")
    if (rate != 2400 or x.shape != (len(notes), 312) or not np.isfinite(x).all()
            or [row["event"] for row in audio] != list(range(len(notes)))):
        raise ValueError("Misaligned vibration traces or strike events")
    if traces is not None:
        _verify_audio(traces / (seat + ".audio.npy"), trace_sha, notes, offset, audio)

    # One approximate half main-lobe width for the four-term Blackman-Harris
    # window. Zero-padding does not improve the 130 ms physical resolution.
    guard_hz = 4 * rate / x.shape[1]
    rows = []
    for i, (note, trace, y) in enumerate(zip(notes, x, audio, strict=True)):
        hann, broad = _estimate(trace, rate, "hann")
        bh = measure(trace, rate, "blackmanharris")
        target = 440 * 2**((note["channel"] + offset - 69) / 12)
        if target >= rate / 2 or target <= FLOOR_HZ:
            raise ValueError(f"Out-of-band mechanical target at event {i}")
        stem_error = _cents(y.get("peak_hz"), target)
        if stem_error is not None and not np.isclose(stem_error, y["cents"], atol=1e-6):
            raise ValueError(f"Inconsistent audio pitch at event {i}")
        audible = _passes(stem_error)
        error = _cents(hann, target)
        alternative = _cents(bh, target)
        rows.append(dict(index=i, target_hz=target, full_hann_bin_hz=broad,
                         hann_hz=hann, cents=error, match=_case(error, audible),
                         bh_hz=bh, bh_cents=alternative, bh_match=_case(alternative, audible),
                         stem_cents=stem_error,
                         target_near_nyquist=target >= rate/2 - guard_hz))

    return {
        "audio_sha256": trace_sha,
        "stem_recomputed": traces is not None,
        "total": len(rows),
        "measurement": {
            "mechanical_rate_hz": rate, "mechanical_samples": x.shape[1],
            "start_after_impact_ms": 10, "duration_ms": 130, "fft_length": NFFT,
            "search": "Strongest local peak with bin centre above 65 Hz and below Nyquist",
            "absolute_tolerance_cents": TOLERANCE_CENTS,
            "control_window": "Symmetric four-term Blackman-Harris (bh)",
            "stem": "Whole instrument, 48 kHz, Hann, 65–8000 Hz, see strikes.py",
            "nyquist_hz": rate/2, "nyquist_guard_hz": guard_hz,
            "scope": ("Window sensitivity diagnostic. Near-Nyquist targets are included "
                      "and flagged. Higher modes may alias anywhere in the mechanical "
                      "band. Peak matches do not establish perceived pitch or timbre."),
        },
        "cases": dict(Counter(r["match"] for r in rows)),
        "median_absolute_cents": _median(r["cents"] for r in rows),
        "bh_cases": dict(Counter(r["bh_match"] for r in rows)),
        "bh_median_absolute_cents": _median(r["bh_cents"] for r in rows),
        "within_30": {k: sum(_passes(r[key]) for r in rows)
                      for k, key in (("hann", "cents"), ("bh", "bh_cents"),
                                     ("stem", "stem_cents"))},
        "full_hann_below_65": sum(r["full_hann_bin_hz"] is not None and
                                  r["full_hann_bin_hz"] < FLOOR_HZ for r in rows),
        "targets_near_nyquist": sum(r["target_near_nyquist"] for r in rows),
        "rows": rows,
    }


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--traces", type=Path,
                        help="Optional directory containing the original .audio.npy stems. "
                             "Verify hashes and recompute every audio peak.")
    parser.add_argument("--dest", type=Path)
    args = parser.parse_args()
    results = {}
    for k, off in (("piano", 21), ("marimba", 45)):
        result = compare(args.reports, k, off, args.traces)
        results[k] = result
        print(k, result["total"], result["within_30"],
              "near Nyquist", result["targets_near_nyquist"])
    if args.dest:
        args.dest.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
