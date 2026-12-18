"""Local-only browser gallery with a pinned, separately installed preview pack."""
from __future__ import annotations

import argparse
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import webbrowser
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assets import (CAT, PACKS, ROOT, catalog, check, encode, header, read,
                    require_path, sha, write_pack)

LOCK = CAT / "web.lock.json"
DEFAULT = PACKS / "web-assets.zip"
DEST = ROOT / "packs" / "web"
CREDITS = ("NOTICE.txt", "resonantlab/THREE-LICENSE.txt", "runs/bowed/NOTICE.md")


def source_data(source, names):
    for name in names:
        require_path(name)
        path = CAT / name if name.startswith("licenses/") else source / name
        yield name, path.read_bytes()


def make_lock(source):
    names = ["licenses/" + k for k in CREDITS]
    for k, row in catalog().items():
        names.extend((k + "/model.usdc", k + "/preview.bin"))
        if row["input"] == "tool":
            names.append(k + "/arm.bin")
        names.extend(p.relative_to(source).as_posix() for p in sorted((source / k).glob("*.png")))
    files = {n: dict(bytes=len(d), sha256=sha(d)) for n, d in source_data(source, names)}
    LOCK.write_bytes(encode(dict(schema=1, files=files)))


def build(source, output):
    files = read(LOCK)["files"]

    def payload():
        for key, data in source_data(source, files):
            check(sha(data) == files[key]["sha256"], f"web source changed {key}")
            yield key, data

    write_pack(output, payload())


def install(pack, dest):
    lock = read(LOCK)
    check(lock["schema"] == 1, "unknown preview pack")
    files = lock["files"]
    check(not dest.is_symlink(), f"refusing symlink {dest}")
    if dest.exists():
        base = dest.resolve()
        for name, meta in files.items():
            require_path(name)
            path = base / name
            check(path.resolve() == path and path.is_file()
                  and sha(path.read_bytes()) == meta["sha256"],
                  f"cache mismatch {name}, specify --dest with a new folder")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp, zipfile.ZipFile(pack) as z:
        staging = Path(temp) / "new"
        header(z, {k: v["bytes"] for k, v in files.items()})
        for key, meta in files.items():
            data = z.read(key)
            check(sha(data) == meta["sha256"], f"web pack mismatch {key}")
            path = staging / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        staging.rename(dest)


def smoke(server):
    """Use the same localhost routes, session token and command order as the UI."""
    import numpy as np
    from resonantlab.gallery import PANELS
    files = read(LOCK)["files"]
    conn = HTTPConnection("127.0.0.1", server.server_port, timeout=45)

    def fetch(path, payload=None):
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(payload), headers={
                "X-Session": server.key, "Origin": server.url, "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read()
        check(response.status == 200 and data, f"{path}: HTTP {response.status}")
        return data

    def model(path, key):
        check(sha(fetch(path)) == files[key]["sha256"], f"bad served model {key}")

    def block_peak(kind):
        params = [knob[-1] for knob in PANELS[kind][3]]
        peak = 0.
        for seq in range(8):
            packet = fetch("/block", dict(kind=kind, start=not seq, owner="check",
                                           event="trigger" if not seq else "next", params=params))
            data = np.frombuffer(packet, "<f4")
            check(len(data) == 1445 and np.isfinite(data).all(), f"bad gallery block {kind}")
            peak = max(peak, float(abs(data[5:]).max()))
        check(peak > 1.e-8, f"silent gallery trigger {kind}")
        return peak

    def step(kind, session, seq, tips):
        cmd = [dict(mode="xyz", values=[*pos, 0.]) for pos in tips]
        packet = fetch("/arm/step", dict(kind=kind, owner=session["owner"],
                       seq=seq, cmd=cmd, pedals=[0, 0, 0]))
        n = struct.unpack_from("<I", packet)[0]
        info = json.loads(packet[4:n + 4])
        samples = np.frombuffer(packet[n + 4:], "<f4")
        check(info["seq"] == seq + 1 and len(samples) == 960 and np.isfinite(samples).all(),
              f"bad arm sequence or audio block {kind}")
        return bool(info["hit"]), float(abs(samples).max())

    try:
        main = fetch("/").decode()
        arm = fetch("/arm").decode()
        check(server.key in main and server.key in arm, "missing gallery setup")
        for resource in ("/three.js", "/arm.js", "/arm.css", "/arm_scene.js"):
            fetch(resource)
        items = json.loads(arm.split('type="application/json">', 1)[1].split("</script>", 1)[0])
        check({x["kind"] for x in items["items"]} == set(catalog()), "catalog mismatch")
        owners = {row["kind"] for row in items["items"] if row["live"]}
        check(owners == {k for k, row in catalog().items() if row["input"] == "tool"},
              "arm model selection mismatch")
        peaks, home_peaks = {}, {}
        for item in items["items"]:
            k = item["kind"]
            model("/" + k, k + "/preview.bin")
            peaks[k] = block_peak(k)
            if item["live"]:
                model("/arm-model/" + k, k + "/arm.bin")
                room = json.loads(fetch("/arm/open", {"kind": k}))
                _, home_peaks[k] = step(k, room, 0, room["spec"]["home"])
        session = json.loads(fetch("/arm/open", {"kind": "triangle"}))
        idle, driven = [], []
        home = np.array(session["spec"]["home"])
        hit = False
        for seq in range(16):
            tips = home.copy()
            if 4 <= seq < 9:
                tips[1, 2] = -.008
            contact, peak = step("triangle", session, seq, tips)
            hit |= contact
            (idle if seq < 4 else driven).append(peak)
        check(hit and max(driven) > 1.e-8 and max(idle) <= 1.e-10, "arm contact control failed")
        return dict(previews=len(items["items"]), arm_models=len(owners),
                    gallery_triggers=len(peaks), arm_starts=len(home_peaks),
                    arm_initial_sound=[k for k, p in home_peaks.items() if p > 1.e-10],
                    triangle_peak=peaks["triangle"], arm_steps=len(idle + driven),
                    arm_triangle_peak=max(driven), arm_idle_peak=max(idle), contact=hit)
    finally:
        conn.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pack", type=Path, default=DEFAULT)
    cli.add_argument("--dest", type=Path, default=DEST)
    cli.add_argument("--build", type=Path, metavar="SOURCE_ASSETS")
    cli.add_argument("--update-lock", action="store_true", help="pin a reviewed source for --build")
    cli.add_argument("--port", type=int, default=0)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--open", action="store_true")
    cli.add_argument("--arm", action="store_true")
    args = cli.parse_args()
    if args.build:
        if args.update_lock:
            make_lock(args.build)
        build(args.build, args.pack)
        print(args.pack)
        return
    check(not args.update_lock, "--update-lock requires --build")
    check(0 <= args.port <= 65535, "invalid port")
    install(args.pack, args.dest)
    os.environ["RESONANTLAB_ASSETS"] = str(args.dest.resolve())
    sys.path.insert(0, str(ROOT))
    from resonantlab.gallery import Local
    with Local(args.port) as server:
        if args.check:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                print(json.dumps(smoke(server), indent=2))
            finally:
                server.shutdown()
                thread.join()
        else:
            url = server.url + ("/arm" if args.arm else "/")
            print(url, flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ImportError, ValueError, zipfile.BadZipFile) as exc:
        sys.exit(f"web: {exc}")
