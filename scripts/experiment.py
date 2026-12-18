"""Run small reference tasks on a CPU, or recheck an existing run from disk."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from resonantlab import guitar, meter, triangle
from tasks.impact.verifier import verify as check_impact
from tasks.string.verifier import verify as check_string

CASES = {"string": (guitar, check_string), "impact": (triangle, check_impact)}


def run(name, output, check_only=False):
    engine, verify = CASES[name]
    path = Path(output) / name
    task = json.loads((ROOT / "tasks" / name / "task.json").read_text())
    if not check_only:
        path.mkdir(parents=True, exist_ok=False)
        for key, options in task["conditions"].items():
            trace = engine.simulate(**options, duration=2.0)
            meter.write(path / f"{key}.wav", trace["audio"])
            data = {"force": trace["force"], "displacement_m": trace["displacements"]}
            if name == "impact" and not options.get("miss"):
                ratio = trace["meta"]["energy_ratio"]
                if ratio is None or not np.isfinite(ratio):
                    raise ValueError(f"Missing contact energy for {key}")
                data["energy_ratio"] = float(ratio)
            np.savez_compressed(path / f"{key}.npz", **data)
    traces = {}
    for key in task["conditions"]:
        with np.load(path / f"{key}.npz", allow_pickle=False) as data:
            f = data["force"]
            sr, wav = meter.read(path / f"{key}.wav")
            if (sr != 48000 or f.shape != wav.shape or len(wav) != 96000
                    or not np.isfinite(wav).all() or not np.isfinite(f).all() or not np.isfinite(data["displacement_m"]).all()):
                raise ValueError(f"Invalid sample data for {key}")
            traces[key] = {"peak_force_N": float(np.max(np.abs(f)))}
            if name == "impact" and not task["conditions"][key].get("miss"):
                if "energy_ratio" not in data or not np.isfinite(float(data["energy_ratio"])):
                    raise ValueError(f"Missing contact energy for {key}")
                traces[key]["energy_ratio"] = float(data["energy_ratio"])
    result = dict(id=task["id"], controls=task["conditions"], traces=traces,
                  **verify(task, path, traces))
    if not check_only:
        (path / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=[*CASES, "all"])
    parser.add_argument("--output", default="runs/first")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    success = True
    for name in (CASES if args.name == "all" else [args.name]):
        result = run(name, args.output, args.check_only)
        print(name, "PASS" if result["passed"] else "FAIL", Path(args.output) / name)
        success &= result["passed"]
    sys.exit(0 if success else 1)
