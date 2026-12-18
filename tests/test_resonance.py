"""Regression checks for blind band-limited peak diagnostics."""
import json
from pathlib import Path

import numpy as np
import pytest

from tasks.octet.resonance import compare, measure

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def test_low_frequency_leakage_and_whole_stem_are_separate():
    t = np.arange(312) / 2400
    trace = np.sin(2*np.pi*26.5*t) + 0.001*np.sin(2*np.pi*440*t)
    original = trace.copy()
    assert 65 < measure(trace, 2400) < 100
    assert measure(trace, 2400, "blackmanharris") == pytest.approx(440, abs=0.1)
    assert measure(np.zeros_like(t), 2400) is None
    np.testing.assert_array_equal(trace, original)


@pytest.mark.parametrize("seat,offset", [("piano", 21), ("marimba", 45)])
def test_mechanical_audit_keeps_audio_counts(seat, offset):
    audit = compare(REPORTS, seat, offset)
    stem = json.loads((REPORTS / "strikes.json").read_text())[seat]
    assert audit["total"] == stem["total"]
    assert audit["within_30"]["stem"] == stem["within_30"]
    assert not audit["stem_recomputed"]
    for field in ("cases", "bh_cases"):
        counts = audit[field]
        assert sum(counts.values()) == audit["total"]
        assert counts.get("both", 0) + counts.get("stem_only", 0) == stem["within_30"]
    # Reject non-finite values even in the raw rows.
    json.dumps(audit, allow_nan=False)


def test_nyquist_guard_and_input_consistency(tmp_path):
    seat = "piano"
    src = "source"
    stem = {"audio_sha256": src, "readback_sha256": "run"}
    (tmp_path / "mix.json").write_text(json.dumps({"stems": {seat: stem}}))
    event = {"event": 0, "reason": "short_or_silent"}
    (tmp_path / "strikes.json").write_text(json.dumps({seat: {"rows": [event]}}))
    notes = {"source_hash": "run", "notes": [{"channel": 65}]}
    (tmp_path / "piano.verified.json").write_text(json.dumps(notes))
    x = np.sin(2*np.pi*1175*np.arange(312)/2400)[None, :]
    np.savez(tmp_path / "piano.vibration.npz", rate=2400, traces=x, audio_sha=src)
    audit = compare(tmp_path, seat, 21)
    assert audit["targets_near_nyquist"] == 1
    assert audit["cases"] == {"mechanical_only": 1}
    with pytest.raises(ValueError, match="Out-of-band"):
        compare(tmp_path, seat, 22)
    np.save(tmp_path / "piano.audio.npy", x)
    with pytest.raises(ValueError, match="Wrong instrument stem"):
        compare(tmp_path, seat, 21, tmp_path)
    notes["source_hash"] = "other"
    (tmp_path / "piano.verified.json").write_text(json.dumps(notes))
    with pytest.raises(ValueError, match="Mismatched stem or robot readback"):
        compare(tmp_path, seat, 21)
