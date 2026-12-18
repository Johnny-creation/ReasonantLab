"""Pair each 5 s studio take with its own measured stem and export the README loops."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from solo_studio import SHOTS, N, RATE

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("renders", type=Path, help="Per-seat outputs of solo_studio.py")
    parser.add_argument("--source", type=Path, default=ROOT / "runs/octet/sound/sound")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/media/octet")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    mix = json.loads((ROOT / "reports/mix.json").read_text())
    if mix["preview"] or mix["sha256"] != json.loads((ROOT / "reports/delivery.json").read_text())["wav_sha256"]:
        raise ValueError("Use the concert master, not a rehearsal")
    args.output.mkdir(parents=True, exist_ok=True)
    report = {}
    for seat, (first, *_) in SHOTS.items():
        take = args.renders / seat
        capture = json.loads((take / "capture.json").read_text())
        if (capture["players"] != [seat] or capture["frames"] != N or capture["fps"] != RATE
                or capture["first"] != first or capture["preview"] or capture["max_error_frames"] > 1e-4):
            raise ValueError(f"Wrong render for {seat}")
        info = mix["stems"][seat]
        path = args.source / f"{seat}.audio.npy"
        if digest(path) != info["audio_sha256"]:
            raise ValueError(f"Different take: {seat}")
        mono = np.load(path, mmap_mode="r", allow_pickle=False)
        samples = mono[first*48000//RATE:(first+N)*48000//RATE]
        # Concert level and pan, with the other seven voices muted.
        stereo = samples[:, None] * np.array(info["relative_gain"]) * mix["global_gain"]
        if stereo.shape != (240000, 2) or not 0 < np.max(np.abs(stereo)) < 1:
            raise ValueError(f"Invalid stem for {seat}")
        ff = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
        src = ff + ["-i", str(take/"silent.mp4")]
        mp4, gif, still = [args.output / f"{seat}.{ext}" for ext in ("mp4","gif","jpg")]
        subprocess.run(src + ["-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "pipe:0",
                              "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                              "-c:a", "aac", "-b:a", "224k", "-movflags", "+faststart",
                              "-metadata", f"title=Canon in D · {seat}",
                              "-metadata", "artist=ReasonantLab", "-metadata", "composer=Johann Pachelbel",
                              "-metadata", "comment=Adapted for eight robots. Typesetting: Michael Fischer v. Mollard (2015), Mutopia-2015/09/02-2047, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/",
                              str(mp4)], input=stereo.astype("<f4").tobytes(), check=True)
        loop = ("trim=start_frame=60:end_frame=180,setpts=PTS-STARTPTS,fps=16,"
                "scale=320:240:flags=lanczos,split[a][b];[a]palettegen[p];"
                "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
        subprocess.run(src + ["-an", "-vf", loop, "-loop", "0", "-final_delay", "6", str(gif)], check=True)
        subprocess.run(src + ["-an", "-ss", "1.25", "-vf", "scale=640:480:flags=lanczos",
                              "-frames:v", "1", "-q:v", "2", str(still)], check=True)
        encoded = subprocess.check_output(ff + ["-i", str(mp4), "-vn", "-f", "f32le", "pipe:1"])
        actual = np.frombuffer(encoded,dtype="<f4").reshape(-1,2)[:len(stereo)]
        corr = [float(np.corrcoef(a,b)[0,1]) for a,b in zip(actual.T,stereo.T)]
        if not all(v > .98 for v in corr):
            raise ValueError(f"Audio does not match {seat}: {corr}")
        report[seat] = dict(capture, stem_sha256=info["audio_sha256"], audio_correlation=corr,
                            animation_sha256=info["animation_sha256"], gif_frames=[60,180],
                            files={x.name:digest(x) for x in (gif,mp4,still)})
        print(seat, min(corr), gif.stat().st_size, flush=True)
    (ROOT/"reports/studio-solos.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main()
