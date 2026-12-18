"""Check the public aggregate, or reproduce it from a private local experiment."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tasks.solo.verifier import HERE, read, summarize, verify


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    review = commands.add_parser("verify", help="check aggregate counts and optionally all sources")
    review.add_argument("--source", type=Path)
    review.add_argument("--report", type=Path, default=HERE / "summary.json")
    build = commands.add_parser("summarize", help="read a private archive and write only aggregates")
    build.add_argument("--source", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if args.command == "summarize":
        report = summarize(args.source)
        verify(report)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
        print("Wrote aggregate measurements only.")
    else:
        report = read(args.report)
        verify(report)
        if args.source:
            if report != summarize(args.source):
                sys.exit("Aggregate differs from local evidence.")
            print("Matched source measurements, previous-step feedback and delivered PCM.")
        else:
            print("Aggregate consistency only. Pass --source to check private measurements.")
    for name, record in report["trials"].items():
        print(f"{name}: attacks {record['attack_ok']}/{record['attacks']}, "
              f"sustained windows {record['both']}/{record['windows']}, "
              f"all windows {record['all_windows_ok']}/{record['attacks']}")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, IndexError, ImportError) as exc:
        sys.exit(f"solo: {exc}")
