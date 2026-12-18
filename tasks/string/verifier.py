"""Measure the rendered pressure signal, never use the assigned note as an estimate."""
from math import sqrt

from resonantlab.meter import measure


def verify(task, path, traces):
    rows = {key: measure(path / f"{key}.wav", "guitar") for key in task["conditions"]}
    for key in ("pluck", "retune"):
        if rows[key]["peak"] <= 0 or traces[key]["peak_force_N"] <= 0:
            raise ValueError("Missing pluck")
    target = sqrt(task["conditions"]["retune"]["tension"] / task["conditions"]["pluck"]["tension"])
    actual = rows["retune"]["tracked_hz"] / rows["pluck"]["tracked_hz"]
    ok = (abs(actual / target - 1) <= task["relative_ratio_tolerance"]
          and rows["release"]["peak"] == traces["release"]["peak_force_N"] == 0)
    return {"passed": ok, "measured_ratio": actual, "ideal_ratio": target, "measurements": rows}
