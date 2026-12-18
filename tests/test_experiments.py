from pathlib import Path
import numpy as np
import pytest
from scripts.experiment import run


def test_corrupted_contact_energy_is_rejected(tmp_path):
    assert run("impact", tmp_path)["passed"]
    path = tmp_path / "impact/strike.npz"
    with np.load(path) as f:
        saved = {k: f[k] for k in f.files if k != "energy_ratio"}
    for kwargs in (saved, {**saved, "energy_ratio": np.inf}):
        np.savez(path, **kwargs)
        with pytest.raises(ValueError, match="contact energy"):
            run("impact", tmp_path, True)


def test_swapped_audio_fails_blind_recheck(tmp_path):
    assert run("string", tmp_path)["passed"]
    directory = tmp_path / "string"
    (directory/"retune.wav").write_bytes((directory/"pluck.wav").read_bytes())
    assert not run("string", tmp_path, True)["passed"]
