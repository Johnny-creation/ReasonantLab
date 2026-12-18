"""Build portable packs from a completed concert, leaving the working tree untouched."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import zipfile

repo = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("performance", type=Path)
parser.add_argument("destination", type=Path)
parser.add_argument("groups", nargs="+", choices=["motion", "sound", "stage"])
args = parser.parse_args()
base = args.performance.resolve()
args.destination.mkdir(exist_ok=True)
seats = json.loads((repo/"tasks/octet/reach.json").read_text())["seats"]
for group in args.groups:
    files = {"NOTICE.md": repo / "docs/ensemble-notice.md"}
    if group == "motion":
        for k in ("h2_detailed", "g1"):
            path = base.parent/"robots"/k
            for f in path.rglob("*"):
                if f.is_file() and not f.name.startswith("."):
                    files[str(f.relative_to(base.parent))] = f
        for variant in ("shell","shell_cello"):
            path=base/"bowed"/"study"/variant
            for f in path.rglob("*"):
                if f.suffix in (".urdf",".stl") or f.name in ("manifest.json","ballast.json"):
                    files["concert/"+str(f.relative_to(base))]=f
        for seat in seats:
            for name in ("targets/_.npz", "scenes/_.json", "scenes/_.usdc", "out/_.json", "out/_.npz", "rigs/_.json"):
                path = name.replace("_", seat)
                files["concert/"+path] = base/path
    elif group == "sound":
        for seat in seats:
            matches = list(base.glob("*/"+seat+".audio.npy"))
            assert len(matches) == 1, matches
            files["sound/"+seat+".audio.npy"] = matches[0]
        files["sound/mix.json"] = base/"Canon-Physics.json"
    elif group == "stage":
        for name in [*seats, "Hall", "Lens", "Octet"]:
            file = name + (".usda" if name=="Octet" else ".usdc")
            files["stage/"+file] = base/"rtx48"/file
        files["stage/shots.json"] = base/"tests/shots.json"
    archive = args.destination/("octet-"+group+".zip")
    members = {}
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            members[name] = dict(bytes=len(data), sha256=sha256(data).hexdigest())
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data, compresslevel=2)
    info = {"filename":archive.name,"sha256":sha256(archive.read_bytes()).hexdigest(),"members":members}
    (repo/f"tasks/octet/{group}.lock.json").write_text(json.dumps(info,indent=2)+"\n")
    print(archive.name, len(members), archive.stat().st_size)
