"""Index, pack and inspect signed, standalone Studio instruments (offline)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "catalog"
PACKS = ROOT.parent / "ResonantLab-Packs"
INSTRUMENTS = PACKS / "instruments-72.zip"
GROUPS = ("Strings", "Impact", "Air")
ATTRIBUTIONS = ("NOTICE.txt", "resonantlab/THREE-LICENSE.txt", "runs/bowed/NOTICE.md")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(path):
    return json.loads(path.read_text("utf-8"))


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require_path(name):
    check(isinstance(name, str) and all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", x) and x not in (".", "..")
        for x in name.split("/")
    ), f"unsafe path {name!r}")


def usd_info(path):
    """Called with just one USDZ in a private directory, with no sibling textures."""
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdUtils

    path = path.resolve()
    stage = Usd.Stage.Open(str(path))
    root = stage.GetDefaultPrim()
    check(root and str(root.GetPath()) == "/Instrument" and
          len(stage.GetPseudoRoot().GetChildren()) == 1, path)
    check(stage.GetPrimAtPath("/Instrument/Frames/Play") and
          UsdGeom.GetStageUpAxis(stage) == "Z" and UsdGeom.GetStageMetersPerUnit(stage) == 1
          and UsdPhysics.GetStageKilogramsPerUnit(stage) == 1, path)
    layers, files, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(path)))
    prefix = str(path) + "["
    check(not missing and all(l.realPath == str(path) or l.realPath.startswith(prefix)
                              for l in layers)
          and all(str(f).startswith(prefix) for f in files), f"external dependency in {path}")
    attrs = {key: root.GetAttribute("rl:" + key).Get() for key in
             ("engine", "excitation", "kind", "mechanism", "controls",
              "controlHz", "audioHz", "solverSHA256")}
    check(path.stem == attrs["kind"], path)
    visible = colliders = rigid = 0
    for prim in stage.Traverse():
        if prim.IsA(UsdGeom.Mesh) and UsdGeom.Imageable(prim).ComputeVisibility() != "invisible":
            visible += 1
        if prim.HasAPI(UsdPhysics.CollisionAPI) and UsdPhysics.CollisionAPI(
                prim).GetCollisionEnabledAttr().Get():
            colliders += 1
        rigid += prim.HasAPI(UsdPhysics.RigidBodyAPI)
    check(visible and colliders and files, f"incomplete geometry in {path}")
    return dict(input=attrs["excitation"], engine=attrs["engine"],
                mechanism_zh=attrs["mechanism"], controls=list(attrs["controls"]),
                control_hz=int(attrs["controlHz"]), audio_hz=int(attrs["audioHz"]),
                solver_sha256=attrs["solverSHA256"], visible_meshes=visible,
                collision_prims=colliders, rigid_body_prims=rigid, texture_files=len(files))


def signed_paths(source):
    return {name: code for code, name in (line.split(maxsplit=1) for line in
            (source / "SHA256SUMS").read_text("utf-8").splitlines() if line.strip())}


def source_path(key):
    return ("" if key == "classical_guitar" else "Lab/") + f"Assets/{key}.usdz"


def measure(source):
    """Maintainer command. The two upstream packages have different solver revisions."""
    lab = source / "Lab"
    files = signed_paths(source)
    groups = {k: (group, trial) for group in GROUPS
              for k, trial in read(lab / group / "summary.json").items()}
    evidence = read(source / "Evidence/isaac71.json")
    labels = read(lab / "comparison.json")
    cards = []
    for k, meta in sorted(labels.items()):
        check(re.fullmatch("[a-z][a-z0-9_]*", k), k)
        origin = source_path(k)
        data = (source / origin).read_bytes()
        digest = sha(data)
        check(digest == files[origin], f"source mismatch {k}")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / (k + ".usdz")
            path.write_bytes(data)
            geo = usd_info(path)
        card = dict(id=k, name_zh=meta["name"], family=meta["family"],
                    path=f"instruments/{k}/{k}.usdz", bytes=len(data), sha256=digest, **geo)
        if k == "classical_guitar":
            meters = read(source / "Evidence/metrics.json")["Standard"]["source_meter"]
            card.update(driver="FreeBinding", group="Guitar",
                        input_shape="N x tools x 3, world metres",
                        limitation_zh="固定琴体。弦钮几何为静态，琴头新版仅做局部碰撞复核。单音夹具成绩不代表机器人完成曲目。",
                        historical=dict(source="Evidence/metrics.json", fixture="Standard",
                                        reference="Meta Nylon Guitar",
                                        reference_url="https://github.com/facebookincubator/Meta-open-sound/tree/"
                                                      "514c926efecdb3c7812bf00eedf8e5c8d61dd681/systems/"
                                                      "instruments/meta-nylon-guitar",
                                        trials=meters["n"],
                                        within_10_cents=meters["std_cents"]["within10"],
                                        reference_pairs=meters["ref_cents"]["n"],
                                        reference_within_10_cents=meters["ref_cents"]["within10"]))
        else:
            group, trial = groups[k]
            run = evidence[k]
            check(run["group"] == group and run["profile"] == trial["kept"], k)
            card.update(driver="Voice", group=group,
                        input_shape="N x channels, supply" if group == "Air" else
                                    "N x 2 x 3, local metres",
                        limitation_zh=trial["limit"],
                        historical=dict(source="Evidence/isaac71.json",
                                        trial_change_zh=trial["mechanism"],
                                        reference=trial["reference"],
                                        reference_url=trial.get("url", trial.get("reference_url")),
                                        reference_sha256=trial.get("ref_sha", trial.get("sha256",
                                                         trial.get("reference_sha256"))),
                                        candidate_selected=trial["kept"],
                                        js48_selected=run["selected"]["js"],
                                        js48_interactive=run["interactive"]["js"]))
        cards.append(card)
    compact = [k for k in cards[0] if k not in ("controls", "historical")]
    for card in cards:
        folder = CAT / card["id"]
        folder.mkdir(exist_ok=True)
        (folder / "asset.json").write_bytes(encode(card))
    index = dict(schema=1, source="IsaacSim-Studio",
                 instruments=[{k: row[k] for k in compact} for row in cards])
    (CAT / "instruments.json").write_bytes(encode(index))
    lines = ["# 乐器索引 · Instrument catalog", "",
             "[使用说明](../docs/assets.md) · [机器可读清单](instruments.json)", "",
             "[拉弦 8](families/bowed.md) · [拨弦与击弦 12](families/plucked.md) · [键盘与自由簧 8](families/keys.md) · [气鸣 16](families/winds.md) · [铜管 4](families/brass.md) · [鼓与打击 17](families/percussion.md) · [条板与钟 7](families/bars.md)", "", "点击乐器名查看特写和独立加载命令。网格数统计可见网格，碰撞图元可能包含代理形状。",
             "", "| 乐器 | ID | 输入 | 可见网格 | 碰撞图元 | 当前边界 |",
             "|---|---|---|---:|---:|---|"]
    for row in sorted(cards, key=lambda x: (x["family"], x["id"])):
        k = row["id"]
        limit = row["limitation_zh"].replace("|", " / ")
        lines.append(f"| [{row['name_zh']}]({k}/README.md) | `{k}` | {row['input']} | "
                     f"{row['visible_meshes']} | {row['collision_prims']} | {limit} |")
    (CAT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Isolated USD loads:", len(cards))


def catalog():
    doc = read(CAT / "instruments.json")
    check(doc["schema"] == 1, "unknown catalog schema")
    rows = {}
    for row in doc["instruments"]:
        k = row["id"]
        check(re.fullmatch("[a-z][a-z0-9_]*", k) and k not in rows, f"invalid ID {k}")
        check(row["path"] == f"instruments/{k}/{k}.usdz", f"unexpected {k} path")
        check(row["group"] in (*GROUPS, "Guitar") and
              (row["group"] == "Guitar") == (k == "classical_guitar") and
              row["input"] == ("air" if row["group"] == "Air" else "tool"),
              f"inconsistent group {k}")
        check(row["input"] in {"tool", "air"} and row["control_hz"] == 2400
              and row["audio_hz"] == 48000, f"bad boundaries {k}")
        check(0 < row["bytes"] < 100_000_000 and re.fullmatch("[0-9a-f]{64}", row["sha256"]),
              f"bad digest or size {k}")
        card = read(CAT / k / "asset.json")
        check(all(card[key] == value for key, value in row.items()) and card["controls"]
              and card["limitation_zh"] and card["historical"], f"inconsistent {k} card")
        rows[k] = card
    check(len(rows) == 72, "expected Studio set of 72")
    return rows


def write_pack(output, entries):
    """Use fixed timestamps and stored payloads so the archive is reproducible."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "pack.zip"
        with zipfile.ZipFile(stage, "w") as z:
            for key, data in entries:
                require_path(key)
                info = zipfile.ZipInfo(key)
                info.create_system = 3
                z.writestr(info, data)
        # Never replace a previous package, even on a concurrent build.
        os.link(stage, output)


def header(z, sizes):
    """Treat even names and lengths in the external archive as untrusted."""
    check(len(z.infolist()) == len(sizes), "missing, duplicate or extra archive paths")
    seen = set()
    for entry in z.infolist():
        key = entry.filename
        require_path(key)
        check(entry.orig_filename == key and key not in seen and key in sizes and
              entry.file_size == sizes[key] == entry.compress_size and
              entry.compress_type == zipfile.ZIP_STORED and not entry.flag_bits & 1 and
              not stat.S_ISLNK(entry.external_attr >> 16), f"invalid archive member {key}")
        seen.add(key)


def inventory(rows):
    entries = {"catalog/instruments.json": (CAT / "instruments.json").read_bytes()}
    entries.update({f"catalog/{k}/asset.json": (CAT / k / "asset.json").read_bytes()
                    for k in rows})
    for name in ATTRIBUTIONS:
        entries["licenses/" + name] = (CAT / "licenses" / name).read_bytes()
    return entries


def sources(rows, source):
    yield from inventory(rows).items()
    for k, row in rows.items():
        data = (source / source_path(k)).read_bytes()
        check(sha(data) == row["sha256"], f"source mismatch {k}")
        yield row["path"], data


def selected(z, rows, ids, usd=False):
    """Verify against repository digests, never an archive's own checksums."""
    metadata = inventory(rows)
    sizes = {k: len(v) for k, v in metadata.items()}
    sizes.update({r["path"]: r["bytes"] for r in rows.values()})
    header(z, sizes)
    for key, expected in metadata.items():
        check(z.read(key) == expected, f"metadata mismatch {key}")
    for k in ids:
        row = rows[k]
        data = z.read(row["path"])
        check(sha(data) == row["sha256"], f"asset mismatch {k}")
        if usd:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / (k + ".usdz")
                path.write_bytes(data)
                check(all(row[key] == value for key, value in usd_info(path).items()),
                      f"USD signature mismatch {k}")
        yield row["path"], data


def extract(pack, dest, rows, ids):
    check(not dest.exists() and not dest.is_symlink(), "choose a new destination directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        staging = Path(temp) / "new"
        with zipfile.ZipFile(pack) as z:
            for name, data in selected(z, rows, ids):
                path = staging / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for name, data in inventory(rows).items():
            if name.startswith("licenses/") or name.split("/")[1] in ids or len(ids) == len(rows):
                path = staging / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        staging.rename(dest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("list").add_argument("query", nargs="?", default="")
    sub.add_parser("show").add_argument("id")
    sub.add_parser("index").add_argument("--source", type=Path, required=True)
    build = sub.add_parser("build")
    build.add_argument("--source", required=True, type=Path)
    build.add_argument("--output", type=Path, default=INSTRUMENTS)
    for action in ("verify", "extract"):
        command = sub.add_parser(action)
        command.add_argument("--pack", type=Path, default=INSTRUMENTS if action == "extract" else None)
        command.add_argument("--id", action="append")
        if action == "verify":
            command.add_argument("--usd", action="store_true")
        else:
            command.add_argument("--dest", type=Path, required=True)
    args = cli.parse_args()
    if args.action == "index":
        return measure(args.source)
    rows = catalog()
    if args.action == "list":
        for k, obj in rows.items():
            text = f"{k}\t{obj['name_zh']}\t{obj['family']}\t{obj['input']}"
            if args.query.lower() in text.lower():
                print(text)
    elif args.action == "show":
        print(encode(rows[args.id]).decode("utf-8"), end="")
    elif args.action == "build":
        write_pack(args.output, sources(rows, args.source))
        print(args.output)
    else:
        ids = list(dict.fromkeys(args.id or rows))
        check(all(k in rows for k in ids), "unknown instrument")
        if args.action == "extract":
            extract(args.pack, args.dest, rows, ids)
            print(f"Extracted {len(ids)} to {args.dest}")
        elif args.pack:
            with zipfile.ZipFile(args.pack) as z:
                n = sum(1 for _ in selected(z, rows, ids, args.usd))
            print(f"Verified {n} USDZ payloads" + (" and isolated OpenUSD loads" if args.usd else ""))
        else:
            check(not args.usd and not args.id, "use --pack with --usd or --id")
            inventory(rows)
            print(f"Catalog only: {len(rows)} cards verified (provide --pack to check assets)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError, zipfile.BadZipFile) as exc:
        sys.exit(f"assets: {exc}")
