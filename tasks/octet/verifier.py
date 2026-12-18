"""Independent checks for the eight seats, their readbacks, stem identity and playback."""
from pathlib import Path
import hashlib
import json
import shutil
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
read = lambda path: json.loads(path.read_text())
SEATS = list(read(HERE / "reach.json")["seats"])


def digest(path):
    code = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            code.update(chunk)
    return code.hexdigest()


def check(ok, description):
    if not ok:
        raise ValueError(description)


def extract(group, packs, destination):
    lock = read(HERE / (group+".lock.json"))
    pack = packs/lock["filename"]
    check(digest(pack) == lock["sha256"], f"Unexpected {pack.name}")
    members = lock["members"]
    target = destination / group
    if target.exists():
        raise FileExistsError(f"Choose a new output directory. Found {target}")
    with zipfile.ZipFile(pack) as z:
        check(sorted(z.namelist()) == sorted(members), "Archive entries differ")
        for name, meta in members.items():
            path = target/name
            check(path.resolve().is_relative_to(target.resolve()) and
                  z.getinfo(name).file_size == meta["bytes"], name)
            path.parent.mkdir(exist_ok=True, parents=True)
            with z.open(name) as source, path.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            check(digest(path) == meta["sha256"], name)
    return target


def motion(folder):
    from tasks.octet import audit
    source = folder / "concert"
    rows = {k: audit.verify(source / "out" / (k+".json"), source) for k in SEATS}
    summary = audit.combine(rows)
    expected = read(ROOT/"reports/mechanics.json")
    for seat, row in rows.items():
        row["run"] = "out"
        check(row["hashes"] == expected["seats"][seat]["hashes"], seat)
    for key in ("joint_samples", "full_ensemble", "all_self_collision", "measured_speed_samples",
                "measured_angle_samples", "command_speed_samples", "command_angle_samples"):
        check(summary[key] == expected["summary"][key], key)
    report = dict(seats=rows, summary=summary, fps=48, tolerance=audit.TOL)
    (folder/"measured.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    (folder/"measured.md").write_text(audit.table(report))
    return summary


def sound(folder):
    from scipy.io import wavfile
    spec = read(folder/"sound/mix.json")
    check(set(spec["stems"]) == set(SEATS), "Incomplete ensemble")
    output = np.zeros((194*48000, 2), dtype=np.float64)
    for seat, source in spec["stems"].items():
        path = folder/"sound"/(seat+".audio.npy")
        check(digest(path) == source["audio_sha256"], seat)
        trace = np.load(path, allow_pickle=False)
        check(trace.shape == (len(output),) and np.isfinite(trace).all()
              and trace.std() > 0, seat)
        output += trace.astype(np.float64)[:, None] * source["relative_gain"]
    output *= spec["global_gain"]
    check(np.max(np.abs(output)) < 1, "Clipped master")
    path = folder/"Canon.wav"
    wavfile.write(path, 48000, output.astype("f"))
    return dict(seconds=194, peak=float(np.max(np.abs(output))),
                byte_identical=digest(path)==spec["sha256"], file=str(path))


def stage(folder):
    from pxr import Usd
    path = folder/"stage/Octet.usda"
    stage = Usd.Stage.Open(str(path))
    check(stage and not stage.GetCompositionErrors(), "USD composition")
    check(stage.GetEndTimeCode() == 9311 and stage.GetTimeCodesPerSecond()==48,
          "Stage clock")
    for seat in SEATS:
        check(stage.GetPrimAtPath("/World/"+seat+"/Links/torso_link") and
              stage.GetPrimAtPath("/Concert/Players/"+seat+"/Instrument"), seat)
    return dict(file=str(path), seats=len(SEATS), poses=9312)


def audit_index():
    info = read(ROOT/"reports/mix.json")
    assembly = read(ROOT/"reports/assembly.json")
    measured = read(ROOT/"reports/mechanics.json")
    check(set(SEATS) == set(assembly) == set(info["stems"]) == set(measured["seats"]), "Coverage")
    manifest = {g:read(HERE/(g+".lock.json"))["members"] for g in ("motion","sound","stage")}
    for k in SEATS:
        rig = ROOT/"rigs/octet"/(k+".json")
        model = read(rig)["robot"]
        motion = manifest["motion"]
        check(digest(rig) == motion[f"concert/rigs/{k}.json"]["sha256"], k)
        urdf = (rig.parent / read(rig)["robot_file"]).resolve()
        key = urdf.relative_to(ROOT).as_posix()
        if key.startswith("rigs/bowed/"):
            key = "concert/" + key.removeprefix("rigs/")
        check(digest(urdf) == motion[key]["sha256"]
              == measured["seats"][k]["hashes"]["urdf_sha256"], model)
        check(motion[f"concert/out/{k}.npz"]["sha256"] == assembly[k]["readback_sha256"]
              == measured["seats"][k]["hashes"]["poses_sha256"] == info["stems"][k]["readback_sha256"], k)
        check(manifest["sound"][f"sound/{k}.audio.npy"]["sha256"] == info["stems"][k]["audio_sha256"], k)
        check(manifest["stage"][f"stage/{k}.usdc"]["sha256"] == assembly[k]["layer_sha256"], k)
    shots = read(ROOT/"reports/shots.json")
    check([s["first"] for s in shots] == [0]+[s["end_exclusive"] for s in shots[:-1]]
          and shots[-1]["end_exclusive"]==9312, "Shot sequence")
    return dict(seats=len(SEATS), shots=len(shots), seconds=info["seconds"], evidence="local index only")
