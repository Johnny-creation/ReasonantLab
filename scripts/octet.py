"""Check the local manifest, replay the eight-seat measurements or open a stage."""
import sys
from pathlib import Path
import argparse
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tasks.octet import verifier as v

parser = argparse.ArgumentParser(description=__doc__)
methods = {"motion": v.motion, "sound": v.sound, "stage": v.stage}
parser.add_argument("action", choices=["check", *methods])
parser.add_argument("--packs", type=Path, default=ROOT.parent/"ResonantLab-Packs")
parser.add_argument("--output", type=Path, default=ROOT/"runs/octet")
args = parser.parse_args()
result = v.audit_index()
if args.action in methods:
    result = methods[args.action](v.extract(args.action, args.packs, args.output))
print(json.dumps(result, indent=2))
