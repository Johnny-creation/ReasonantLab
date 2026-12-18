"""Measure the marimba player's upper-arm projection in instrument coordinates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import numpy as np


def describe(delta):
    lateral, forward, down = delta.T.copy()
    pitch = np.degrees(np.arctan2(forward, -down))
    return {
        "frames": len(delta),
        "lateral_abs_mm_p50_p95": np.percentile(abs(lateral), [50, 95]).tolist(),
        "forward_mm_p05_p50_p95": np.percentile(forward,[5,50,95]).tolist(),
        "forward_angle_deg_p05_p50_p95": np.percentile(pitch,[5,50,95]).tolist(),
        "elbow_behind_shoulder_frames": int((forward<0).sum()),
    }


def measure(folder):
    source = folder/'out/marimba.npz'
    rig = json.loads((folder/'rigs/marimba.json').read_text())
    rotation = np.asarray(rig['instrument_world'])[:3,:3]
    if not np.allclose(rotation.T@rotation,np.eye(3)):
        raise ValueError("Non-rigid instrument transform")
    info = {"source_sha256":sha256(source.read_bytes()).hexdigest(),
            "axes":"x across bars, y toward instrument, z upward. Elbow minus shoulder roll. Angles from downward vertical in y-z plane."}
    with np.load(source,allow_pickle=False) as a:
        names = a['links'].tolist()
        xyz = a['poses'][:,:,:3].astype(float)
        if len(xyz)!=9312 or not np.isfinite(xyz).all():
            raise ValueError("Malformed link measurements")
        for side in ["right","left"]:
            delta=xyz[:,names.index(side+'_elbow_link')]-xyz[:,names.index(side+'_shoulder_roll_link')]
            mm=np.linalg.solve(rotation,delta.T).T*1000
            info[side]={"frame_368_mm":mm[368].tolist(),"all":describe(mm),
                        "frames_368_687":describe(mm[368:688]),"frames_5488_5807":describe(mm[5488:5808])}
    return info


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("concert",type=Path,nargs="?",default=Path("runs/octet/motion/concert"))
    print(json.dumps(measure(p.parse_args().concert),indent=2,allow_nan=False))
