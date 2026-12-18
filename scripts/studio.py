"""Run Studio contact and pressure solvers against verified standalone USDZ files."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from assets import (CAT, INSTRUMENTS, PACKS, catalog, check, encode, header, read,
                    require_path, selected, sha, signed_paths, write_pack)

LOCK = CAT / "studio.lock.json"
RUNTIME = PACKS / "studio-72.zip"
ENGINES = ("Lab/Runtime", "Runtime")
CATALOG_PATH = "resonantlab/catalog.json"
CATALOGS = {base + "/" + CATALOG_PATH for base in ENGINES}


def public_payload(name, data):
    """Only the private provenance field changes between the calibrated and portable builds."""
    if name not in CATALOGS:
        return data
    doc = json.loads(data)
    doc.pop("source", None)
    check(set(doc) == {"revision", "mechanisms", "types"}, "review new catalog fields")
    return encode(doc)


def runtime_pair(lock, base):
    """Reconstruct both tools.physical_revision fingerprints from the same verified files."""
    original, public = hashlib.sha256(), hashlib.sha256()
    for name, meta in sorted(lock["files"].items()):
        if (not name.startswith((base + "/resonantlab/", base + "/tools/"))
                or Path(name).suffix not in (".py", ".c", ".h", ".json", ".npz", ".npy")):
            continue
        prefix = (name[len(base) + 1:] + "\0").encode()
        public.update(prefix + bytes.fromhex(meta["sha256"]))
        digest = meta["source_sha256"] if name in CATALOGS else meta["sha256"]
        original.update(prefix + bytes.fromhex(digest))
    return original.hexdigest(), public.hexdigest()


def runtime_dir(row):
    return "Runtime" if row["group"] == "Guitar" else "Lab/Runtime"


def make_lock(source, rows):
    """Only used by maintainers when ingesting a reviewed Studio source snapshot."""
    sums = signed_paths(source)
    comp = read(source / "Lab/comparison.json")
    pairs = read(source / "Lab/Evidence/pairs.json")
    lock = {"schema": 1, "files": {}, "motion": {}}

    def add(name):
        require_path(name)
        data = (source / name).read_bytes()
        check(sha(data) == sums[name], f"source mismatch {name}")
        data = public_payload(name, data)
        entry = lock["files"][name] = {"sha256": sha(data), "bytes": len(data)}
        if name in CATALOGS:
            entry["source_sha256"] = sums[name]
        return name

    for base in ENGINES:
        for path in sorted((source / base).rglob("*")):
            if path.is_file() and path.suffix in {".py", ".c", ".h", ".json", ".npz",
                                                  ".npy", ".md", ".txt"}:
                add(path.relative_to(source).as_posix())
    for key, row in rows.items():
        if row["group"] == "Guitar":
            continue
        if row["group"] == "Air":
            trial = comp[key]["eval"]
            category = "Notes" if trial["note"] else "Isaac"
            name = Path(trial["analysis_file"]).with_suffix(".npz")
            files = [add(f"Lab/Evidence/{category}/{name}")]
        else:
            files = [add(f"Lab/Evidence/Isaac/{key}.npz")]
            if row["group"] == "Strings":
                path = Path(pairs[key]["analysis_file"]).with_suffix(".npz")
                name = f"Lab/Evidence/Notes/{path}"
                if (source / name).is_file():
                    files.append(add(name))
        lock["motion"][key] = files
    for row in rows.values():
        original, _ = runtime_pair(lock, runtime_dir(row))
        check(original == row["solver_sha256"], "source solver changed")
    LOCK.write_bytes(encode(lock))


def source_entries(source):
    for name, meta in sorted(read(LOCK)["files"].items()):
        require_path(name)
        data = (source / name).read_bytes()
        if name in CATALOGS:
            check(sha(data) == meta["source_sha256"], f"source catalog changed {name}")
            data = public_payload(name, data)
        check(sha(data) == meta["sha256"], f"source checksum failed {name}")
        yield name, data


def unpack_runtime(pack, dest):
    """Never import code in a downloaded ZIP before checking the local lock."""
    lock = read(LOCK)
    check(lock["schema"] == 1, "unknown Studio lock")
    files = lock["files"]
    with zipfile.ZipFile(pack) as z:
        header(z, {key: meta["bytes"] for key, meta in files.items()})
        for key, spec in files.items():
            data = z.read(key)
            check(sha(data) == spec["sha256"], f"untrusted runtime member {key}")
            if dest:
                path = dest / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
    return len(files)


def fixture(key, group, inputs):
    """Return excited and unexcited boundary knots. No WAV or audio is read."""
    import numpy as np
    if group == "Air":
        with np.load(inputs[0], allow_pickle=False) as src:
            u = src["knots"].copy()
        quiet = u.copy()
        quiet[:, 0] = 0
        return u, quiet, None
    from resonantlab import arms
    from tools.ensemble_drive import local
    with np.load(inputs[0], allow_pickle=False) as src:
        tips, frame = src["positions_m"], src["play_frame"]
    roll = None
    if len(inputs) == 2:
        with np.load(inputs[1], allow_pickle=False) as src:
            tips, roll = src["tips"], src["roll"]
    u = local(tips, frame)
    home = arms.ADAPTERS[key].Adapter(key).spec["home"]
    return u, np.broadcast_to(home, u.shape).copy(), roll


def guitar(stage, withdraw):
    """Move a single sphere across string 1, or raise the same path by 20 mm."""
    import numpy as np
    from resonantlab.freeplay import Tool
    from tools.free_binding import FreeBinding
    driver = FreeBinding(stage, "/Instrument", [Tool(radius=.003, stiffness=1800.)])
    x = .1105
    t = np.arange(1921) / 2400
    y = -2.5 * (.0116 - .0032 * x / .64992307)
    path = np.column_stack((t * 0 + x, y + .006 - .012 * np.clip((t - .05) / .02, 0, 1),
                            t * 0 + .012 + (.020 if withdraw else 0)))
    world = (path @ driver.R + driver.T)[:, None, :]
    result = driver.advance(world)
    return result.audio, world, float(np.max(result.normal))


def voice(stage, mode, u, roll):
    import numpy as np
    from tools.studio_driver import Voice
    solver = Voice(stage, mode=mode)
    chunks = []
    for start in range(0, len(u) - 1, 48):
        s = slice(start, start + 49)
        block = solver.advance(u[s], None if roll is None else roll[s])
        chunks.append(block["audio"].copy())
    return np.concatenate(chunks)


def solve(row, tmp, out, mode):
    import numpy as np
    from pxr import Usd
    from scipy.io import wavfile
    from tools.physical_revision import signature
    key, group = row["id"], row["group"]
    stage = Usd.Stage.Open(str(tmp / row["path"]))
    root = stage.GetDefaultPrim()
    original, public = runtime_pair(read(LOCK), runtime_dir(row))
    revision = root.GetAttribute("rl:solverSHA256")
    check(root.GetAttribute("rl:kind").Get() == key and
          revision.Get() == original == row["solver_sha256"] and public == signature(),
          f"USDZ/runtime mismatch for {key}")
    # Keep the calibrated USDZ immutable. Its driver checks the composed value.
    with Usd.EditContext(stage, stage.GetSessionLayer()):
        check(revision.Set(public), "cannot bind verified runtime in session layer")
    extra = {}
    if group == "Guitar":
        active, u, load = guitar(stage, False)
        control, rest, idle = guitar(stage, True)
        check(load > 0 and idle == 0, "unexpected string contact")
        extra.update(force_peak_N=load, withdrawn_force_peak_N=idle)
        mode = "free_contact"
        roll = None
    else:
        files = read(LOCK)["motion"][key]
        u, rest, roll = fixture(key, group, [tmp / path for path in files])
        active = voice(stage, mode, u, roll)
        control = voice(stage, mode, rest, None)
    check(active.shape == control.shape == ((len(u) - 1) * 20,) and
          np.isfinite(active).all() and np.isfinite(control).all(), f"invalid PCM {key}")
    peak = float(abs(active).max())
    idle = float(abs(control).max())
    stats = dict(id=key, mode=mode, asset_sha256=row["sha256"], solver_sha256=original,
                 runtime_sha256=public,
                 sample_rate_hz=48000, samples=len(active), knots=len(u),
                 peak=peak, idle_peak=idle, rms=float(np.sqrt(np.mean(active.astype(float)**2))),
                 passed=peak > 1e-8 and idle <= 1e-10, **extra)
    # Float WAV at the solver's original scale. Do not play through hardware here.
    for suffix, pcm in (("", active), ("-idle", control)):
        path = out / (key + suffix + ".wav")
        wavfile.write(path, 48000, pcm.astype("<f4"))
        stats["idle_sha256" if suffix else "wav_sha256"] = sha(path.read_bytes())
    gain = .75 / max(peak, 1.e-12)
    wavfile.write(out / (key + "-listen.wav"), 48000,
                  np.rint(active.astype(float) * gain * 32767).astype("<i2"))
    stats["listening_gain"] = gain
    np.savez_compressed(out / (key + ".npz"), active=u, idle=rest,
                        **({"roll": roll} if roll is not None else {}))
    (out / (key + ".json")).write_bytes(encode(stats))
    print(f"{key}: {len(active)} samples, peak={peak:.6g}, idle={idle:.3g}", flush=True)
    return stats["passed"]


def play(args, rows):
    ids = list(rows) if args.all else list(dict.fromkeys(args.ids))
    check(ids and not (args.ids and args.all) and all(k in rows for k in ids),
          "specify instrument IDs or --all")
    groups = defaultdict(list)
    for key in ids:
        groups[runtime_dir(rows[key])].append(key)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for key in ids:
        for suffix in (".json", ".npz", ".wav", "-idle.wav", "-listen.wav"):
            path = out / (key + suffix)
            check(not path.exists() and not path.is_symlink(), f"file already exists {path}")
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory).resolve()
        unpack_runtime(args.runtime, tmp)
        with zipfile.ZipFile(args.assets) as z:
            for name, data in selected(z, rows, ids):
                path = tmp / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        # Both upstream runtimes define 'resonantlab' and 'tools'. Never share imports.
        for base, batch in groups.items():
            env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
            subprocess.run([sys.executable, "-IB", __file__, "_worker", str(tmp),
                            base, str(out), args.mode, *batch], check=True, env=env)


def audit(args, rows):
    """Recheck raw WAVs independently before writing a portable, per-asset CSV."""
    import numpy as np
    from scipy.io import wavfile

    records = []
    for key, row in rows.items():
        record = {"id": key, "group": row["group"]}
        for mode in ("selected", "interactive"):
            folder = getattr(args, mode)
            stats = read(folder / (key + ".json"))
            expected = "free_contact" if row["group"] == "Guitar" else mode
            check(stats["id"] == key and stats["mode"] == expected and
                  stats["asset_sha256"] == row["sha256"] and
                  stats["solver_sha256"] == row["solver_sha256"] and
                  (stats["solver_sha256"], stats["runtime_sha256"]) ==
                  runtime_pair(read(LOCK), runtime_dir(row)), f"mismatched result {key}")
            with np.load(folder / (key + ".npz"), allow_pickle=False) as controls:
                shape = controls["active"].shape
                check(shape == controls["idle"].shape and shape[0] == stats["knots"] and
                      not np.array_equal(controls["active"], controls["idle"]),
                      f"invalid control pair {mode}/{key}")
            record[mode + "_driver"] = expected
            record[mode + "_samples"] = (shape[0] - 1) * 20
            for suffix, digest, field in (("", "wav_sha256", "peak"),
                                          ("-idle", "idle_sha256", "idle_peak")):
                path = folder / (key + suffix + ".wav")
                hz, pcm = wavfile.read(path)
                peak = float(abs(pcm).max())
                check(sha(path.read_bytes()) == stats[digest] and
                      hz == stats["sample_rate_hz"] == 48000 and pcm.dtype == np.float32 and
                      pcm.shape == (stats["samples"],) == (record[mode + "_samples"],) and
                      np.isfinite(pcm).all() and np.isclose(peak, stats[field], rtol=1.e-6, atol=0)
                      and (peak <= 1.e-10 if suffix else peak > 1.e-8),
                      f"invalid signal {path}")
                record[mode + "_" + field] = peak
                record[mode + "_" + digest] = stats[digest]
        records.append(record)
    with args.output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(f"Validated {len(records)} instruments, {len(records)*4} raw WAV files")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="op", required=True)
    build = commands.add_parser("build")
    build.add_argument("--source", type=Path, required=True)
    build.add_argument("--output", type=Path, default=RUNTIME)
    build.add_argument("--update-lock", action="store_true",
                       help="maintainer only, trust and pin the reviewed Studio source")
    commands.add_parser("verify").add_argument("--runtime", type=Path, default=RUNTIME)
    run = commands.add_parser("play")
    run.add_argument("ids", nargs="*")
    run.add_argument("--all", action="store_true")
    run.add_argument("--output", required=True, type=Path)
    run.add_argument("--assets", type=Path, default=INSTRUMENTS)
    run.add_argument("--runtime", type=Path, default=RUNTIME)
    run.add_argument("--mode", choices=("interactive", "selected"), default="selected")
    review = commands.add_parser("audit")
    for name in ("selected", "interactive", "output"):
        review.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    if args.op == "build":
        if args.update_lock:
            make_lock(args.source, catalog())
        write_pack(args.output, source_entries(args.source))
        print(args.output)
    elif args.op == "verify":
        print(f"Verified {unpack_runtime(args.runtime, None)} runtime files")
    elif args.op == "audit":
        audit(args, catalog())
    else:
        play(args, catalog())


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["_worker"]:
            directory, base, output, mode, *names = sys.argv[2:]
            rows = catalog()
            check(base in ENGINES and all(runtime_dir(rows[k]) == base for k in names),
                  "mixed runtime batch")
            sys.path.insert(0, str(Path(directory) / base))
            results = [solve(rows[k], Path(directory), Path(output), mode) for k in names]
            check(all(results), "unexpected response or non-silent control; inspect JSON reports")
        else:
            main()
    except (OSError, KeyError, ImportError, RuntimeError, subprocess.CalledProcessError,
            ValueError, zipfile.BadZipFile) as exc:
        sys.exit(f"studio: {exc}")
