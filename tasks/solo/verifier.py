"""Offline checks of classical-guitar measurements. No score or recording is bundled."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import wave

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


TASK = read(HERE / "task.json")
CONDITIONS = TASK["conditions"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def fundamental(samples):
    """Repeat the archived 6 kHz single-string comb measurement without a target."""
    import numpy as np
    from scipy.signal import find_peaks

    check(samples.shape == (876,) and np.isfinite(samples).all(), "invalid probe window")
    t = np.arange(len(samples), dtype=float)
    t -= t.mean()
    window = np.hanning(len(samples))

    def peaks(data, size, upper, limit, floor):
        centered = data - data.mean() - t * ((t @ data) / (t @ t))
        spectrum = abs(np.fft.rfft(window * centered, size))
        step = 6000. / size
        candidates = find_peaks(spectrum)[0]
        candidates = candidates[(candidates * step >= 65) & (candidates * step < upper)]
        check(len(candidates) and spectrum[candidates].max() > 0, "silent probe")
        amps = spectrum[candidates]
        candidates = candidates[amps > floor * amps.max()]
        top = candidates[np.argsort(-spectrum[candidates])[:limit]]
        left, center, right = np.log(spectrum[top[:, None] + [-1, 0, 1]] + 1.e-25).T
        bins = top + .5 * (left - right) / (left + right - 2 * center + 1.e-29)
        return bins, spectrum[top] / spectrum[top[0]], spectrum

    bins, _, full = peaks(samples, 16384, 950, 7, .055)
    harmonics = np.interp(bins[:, None] * np.arange(1, 5), np.arange(len(full)), full, right=0)
    best = np.argmax(np.sqrt(harmonics) @ [1., .84, .62, .49])
    pitch = bins[best] * 6000 / 16384
    # Check strong 2:3 pairs only with support from partial one or four.
    fine, amp, _ = peaks(samples.astype(float), 32768, 2700, 15, 0.)
    freq = fine * 6000 / 32768
    for a in range(min(len(freq), 4)):
        for b in range(min(len(freq), 4)):
            if min(a, b) or min(amp[a], amp[b]) < .22:
                continue
            lo, hi = freq[a] / 2, freq[b] / 3
            guess = (lo * amp[a] + hi * amp[b]) / (amp[a] + amp[b])
            if not 65 <= guess < 475 or abs(lo - hi) > .006 * guess:
                continue
            if min(abs(pitch / freq[a] - 1), abs(pitch / freq[b] - 1)) > .015:
                continue
            if np.any((abs(freq - guess) < 6) & (amp > .025)) or np.any(
                    (abs(freq - 4 * guess) < 6) & (amp > .04)):
                return float(guess)
    return float(pitch)


def windows(table, attacks, probes=None, frets=None):
    """Recount every window. For the final robot also measure from raw displacement."""
    counts = Counter()
    failed = set()
    pitch = support = both = 0
    for row in table:
        index = int(row["音序"])
        note = attacks[index - 1]
        start_ms = TASK["first_window_ms"] + TASK["stride_ms"] * counts[index]
        instant = float(note["起音秒"]) + .001 * start_ms
        wire, fret = 6 - int(note["弦"]), int(note["品"])
        check(int(row["相对起音ms"]) == start_ms and row["弦"] == note["弦"]
              and int(row["实体品"]) == fret and abs(float(row["窗口起点s"]) - instant) < 1.e-5,
              "window alignment")
        counts[index] += 1
        measured = float(row["盲测Hz"])
        coverage = float(row["窗内持品率%"])
        if probes is not None:
            k = round(instant * 6000)
            detected = fundamental(probes[k:k + 876, wire])
            fraction = frets[round(instant * 2400):round((instant + .146) * 2400), wire]
            check(abs(detected - measured) < .0002 and
                  abs(coverage - 100 * (fraction == fret).mean()) < .001, "window probe mismatch")
        target = 440 * 2 ** (([40, 45, 50, 55, 59, 64][wire] + fret - 69) / 12)
        check(abs(float(row["目标Hz"]) - target) < .0001, "unexpected reference pitch")
        cents = 1200 * math.log2(measured / target)
        if probes is not None and start_ms == TASK["first_window_ms"]:
            # The archive rounds the reference to four decimals only for attacks.
            error = 1200 * math.log2(detected / round(target, 4))
            check(abs(error - float(note["本版音分偏差"])) < .001, "attack probe discrepancy")
        in_tune = abs(cents) <= TASK["pitch_tolerance_cents"]
        held = coverage >= TASK["minimum_support_pct"]
        check(in_tune == bool(int(row["音准通过"])) and abs(cents - float(row["音分偏差"])) < .003,
              "window pitch discrepancy")
        pitch += in_tune
        support += held
        both += in_tune and held
        if not in_tune or not held:
            failed.add(index)
    check(len(counts) == len(attacks) and all(counts[i] == int(x["窗口数"])
          for i, x in enumerate(attacks, 1)), "missing window")
    return dict(windows=len(table), in_tune=pitch, supported=support, both=both,
                all_windows_ok=len(attacks) - len(failed))


def onset_probe(notes, attacks, peak, fret):
    """Recompute contact from peak force and physical fret in the following 85 ms."""
    check(len(notes) == len(attacks), "missing onset rows")
    losses = 0
    for n, (note, attack) in enumerate(zip(notes, attacks), 1):
        check(n == int(note["attack"]) and note["string"] == attack["弦"] and
              note["fret"] == attack["品"] and note["time_s"] == attack["起音秒"], "onset pairing")
        tick = round(float(note["time_s"]) * 2400)
        s, g = 6 - int(note["string"]), int(note["fret"])
        k = tick - 122 + int(peak[tick - 122:tick + 123, s].argmax())
        missed = int((fret[k + 60:k + 264, s] != g).sum())
        contact = missed <= 2 and fret[k, s] == g and peak[k, s] > TASK["minimum_peak_N"]
        losses += missed > 0
        joint = bool(contact and abs(float(note["cents"])) <= TASK["pitch_tolerance_cents"])
        check(abs(float(peak[k, s]) - float(note["peak_N"])) < 1.e-6 and
              missed == int(note["short_lost_bins"]) and int(contact) == int(note["strict_contact"])
              and int(note["both"]) == int(attack["本版接触与起音"]) == joint
              and note["cents"] == attack["本版音分偏差"], "onset contact mismatch")
    return losses


def condition(data, attacks, folder, label, probes=None, frets=None):
    direct = label == "virtual_contacts"
    prefix = "上版" if label == "previous_robot" else "本版"
    errors, gaps, tails = [], [], []
    successes = 0
    for i, entry in enumerate(data):
        error = abs(float(entry["cents" if direct else prefix + "音分偏差"]))
        errors.append(error)
        contact = int(entry["strict" if direct else prefix + "接触与起音"])
        successes += int(contact and error <= TASK["pitch_tolerance_cents"])
        if int(attacks[i]["品"]) > TASK["capo_fret"]:
            gaps.append(float(entry["internal_lost_ms" if direct else prefix + "离品累计ms"]))
            tails.append(float(entry["tail_lost_ms" if direct else prefix + "尾段离品ms"]))
    trace = rows(folder / "持音逐窗.csv")
    sustain = windows(trace, attacks, probes, frets)
    stored = read(folder / "持音统计.json")["all"]
    check(stored["both"] == sustain["both"] and stored["both_all_notes"] == sustain["all_windows_ok"],
          "archived window total disagrees")
    stats = dict(attacks=len(errors), attack_ok=successes, median_abs_cents=round(median(errors), 4),
                 max_abs_cents=max(errors), fretted=len(gaps),
                 internal_ge10ms=sum(x >= TASK["minimum_gap_ms"] for x in gaps),
                 internal_string_s=round(sum(gaps) / 1000, 3),
                 tail_ge100ms=sum(x >= TASK["early_release_ms"] for x in tails),
                 **sustain)
    if not direct:
        shifts = rows(folder / "all_groups.csv")
        stats.update(shift_groups=len(shifts), reviewable=sum(int(d["reliable"]) for d in shifts),
                     extra_shift_sounds=sum(int(d["confirmed"]) for d in shifts))
    return stats


def feedback(take, force, frets):
    import numpy as np
    paths = take / "relay_inputs"
    ledger = read(take / "tests/guard_check.json")
    law = read(take / "tests/law_replay.json")
    check(sha(paths / "relay.npz") == ledger["relay_sha256"] and
          sha(paths / "CodaY.guard.npz") == ledger["guard_sha256"] and
          sha(take / "sound/full/guitar.forces.npz") == ledger["force_sha256"] and
          sha(paths / "relay_feedback.py") == law["controller_sha256"], "controller evidence differs")
    with np.load(paths / "relay.npz", allow_pickle=False) as archive:
        log = archive["feedback"]
    n = len(log)
    with np.load(paths / "CodaY.guard.npz", allow_pickle=False) as plan:
        goals, links = plan["bearing"][:n], plan["links"][:n]
    check(log.shape == (56640, 4, 10) and np.array_equal(goals, log[:, :, 0]) and
          np.array_equal(links[:, :, 0], log[:, :, 4]) and
          force.shape == (n * 10, 4, 6), "control dimensions or plans")
    h, finger = np.nonzero(goals)
    h, finger = h[h > 0], finger[h > 0]
    keys = goals[h, finger]
    strings = 6 - keys // 10

    def errors(lag):
        ticks = (h[:, None] - lag) * 10 + np.arange(10)
        m = force[ticks, finger[:, None], strings[:, None]].mean(axis=1)
        hits = (frets[ticks, strings[:, None]] == keys[:, None] % 10).sum(axis=1)
        return int((abs(m - log[h, finger, 1]) > 1.e-4).sum()), int((hits != log[h, finger, 2]).sum())

    previous, now = errors(1), errors(0)
    check(previous == (0, 0) and now[0] > 0, "expected preceding force block")
    # For each planned interval, test actual load on both fingers, including the
    # correct fret for the receiving finger. Record only anonymous counts.
    transfer = Counter()
    threshold = TASK["transfer_threshold_N"]
    plans = rows(take / "tests/planned_transfers.csv")
    for plan in plans:
        if not int(plan["same_string"]):
            continue
        start, stop = int(plan["start_h"]), int(plan["end_h"])
        old, new = int(plan["old_finger"]) - 1, int(plan["new_finger"]) - 1
        s = 6 - int(plan["old_string"])
        target = int(plan["new_fret"])
        span = slice(start * 10, stop * 10)
        check(np.all(links[start:stop, old, 0] == new + 1)
              and np.all(links[start:stop, old, 1] == s)
              and np.all(goals[start:stop, new] == 10 * (6 - s) + target), "transfer plan")
        outgoing = force[span, old, s] > threshold
        supported = (force[span, new, s] > threshold) & (frets[span, s] == target)
        gate = np.flatnonzero(log[start:stop, new, 3] >= 2)
        strict = bool(gate.size and outgoing[10 * gate[0]:].any())
        transfer["planned"] += 1
        transfer["new_support"] += int(supported.any())
        transfer["support_overlap"] += int((outgoing & supported).any())
        transfer["confirmed_before_release"] += int(strict)
        check(int(plan["new_correct_bins"]) == int(supported.sum())
              and int(plan["new_pass_before_old_release"]) == strict, "transfer evidence")
    return dict(steps=n, finger_ticks=len(h), previous_force_mismatch=previous[0],
                previous_fret_mismatch=previous[1], current_force_mismatch=now[0],
                current_fret_mismatch=now[1], same_string=dict(transfer),
                correction_mm=round(float(log[:, :, 6].max()), 6),
                active_correction_steps=int((log[:, :, 6] > 0).any(axis=1).sum()),
                archived_control_errors=law["total_above_tolerance"])


def release(root, take, relay):
    """Verify the exported PCM against raw acoustic samples and bind to the rendered MP4."""
    import numpy as np
    export = root / "最终演奏"
    manifest = {name: key for key, name in (
        x.split(maxsplit=1) for x in (export / "SHA256.txt").read_text(encoding="utf-8").splitlines())}
    raw = take / "sound/full/guitar.audio.npy"
    evidence = read(relay / "物理来源.json")
    check(sha(raw) == evidence["pcm_sha256"] and not evidence["removed"], "pickup origin")
    samples = np.load(raw, allow_pickle=False, mmap_mode="r")
    signal = export / "吉他原声-48kHz-24bit.wav"
    movie = export / "The-Truth-That-You-Leave.mp4"
    sync = read(take / "tests/segment_sync.json")
    movie_stats = read(take / "tests/quality.json")
    check(sha(movie) == manifest[movie.name] == sync["video_sha256"]
          and sha(signal) == manifest[signal.name] and sha(take / "Truth.wav") == sync["wav_sha256"],
          "export checksums differ")
    worst = 0.
    with wave.open(str(signal)) as f:
        check(f.getnchannels() == 1 and f.getframerate() == 48000 and f.getsampwidth() == 3
              and f.getnframes() == len(samples) == movie_stats["samples"], "PCM format")
        for start in range(0, len(samples), 48000):
            data = np.frombuffer(f.readframes(48000), np.uint8).reshape(-1, 3).astype(np.int32)
            pcm = data @ np.array([1, 256, 65536], dtype=np.int32)
            pcm[pcm >= 8388608] -= 16777216
            reference = samples[start:start + len(pcm)].astype(float)
            check(np.isfinite(reference).all(), "nonfinite pickup")
            worst = max(worst, float(abs(pcm - reference * 8388607).max()))
    check(worst <= 1, "PCM output differs by more than one quantization step")
    chunks = sync["chunks"]
    check(sum(e["frames"] for e in chunks) == movie_stats["decoded_frames"] and
          all(e["lag_samples"] == 0 for e in chunks), "segment synchronization")
    return dict(duration_s=movie_stats["end_s"], frames=movie_stats["decoded_frames"],
                shots=sum(bool(k) for _, k in movie_stats["camera_sequence"]), pcm_samples=len(samples),
                sample_rate_hz=movie_stats["sample_rate"], frame_rate=movie_stats["frame_rate"],
                pcm_max_error_lsb=round(worst, 6), verified_segments=len(chunks),
                archived_max_lag_samples=max(abs(e["lag_samples"]) for e in chunks))


def mechanics(take):
    folder = take / "tests"
    hands = read(folder / "contact_by_hand.json")["hands"]
    bounds = read(folder / "urdf_limits.json")
    motor = read(take / "sound/full/guitar.json")
    wire = read(folder / "wire240.json")
    return dict(dof=motor["dof"], rate_hz=motor["rate"], loop_s=round(motor["loop_s"], 3),
                real_time_factor=round(motor["realtime_factor"], 5),
                rigid_samples=wire["samples"], rigid_overlap_gt_1um=wire["rigid_rows_overlap_gt_1um"],
                measured_speed_over_tolerance=bounds["speed_readback_rad_s"]["samples_gt_0_001"],
                differenced_speed_over_tolerance=bounds["speed_finite_diff_rad_s"]["samples_gt_0_001"],
                max_differenced_excess_rad_s=round(bounds["speed_finite_diff_rad_s"]["peak"], 6),
                **{k: {i: round(hands[k][i], 6) for i in
                       ("count", "above_0_1_mm", "above_0_1_mm_and_3_N", "maximum_mm")}
                   for k in ("left", "right")})


def summarize(source):
    """Only explicit numeric projections leave this function."""
    import numpy as np
    duet = source / "duet"
    lab = duet / "cantando"
    take = duet / "recitalRTX/takes/CodaY"
    snd = take / "sound/full"
    relay = lab / "relay/CodaY"
    baseline = lab / "solo_ref/Scala"
    direct = rows(baseline / "notes.csv")
    attacks = rows(relay / "与上版逐音对照.csv")
    check(len(attacks) == len(direct), "not the same experiment")
    for i, (a, b) in enumerate(zip(attacks, direct), 1):
        check(i == int(a["音序"]) == int(b["index"]) and all(
            a[k] == b[v] for k, v in (("起音秒", "time"), ("小节", "bar"), ("声部", "role"),
                                      ("弦", "string"), ("品", "physical_fret"))), "pairing")
    with np.load(snd / "guitar.forces.npz", allow_pickle=False) as forces:
        peak, frets, force = forces["peak"], forces["fret"], forces["pertool"][:, 1:5]
    controls = feedback(take, force, frets)
    partial = onset_probe(rows(relay / "起音检查.csv"), attacks, peak, frets)
    probes = np.load(snd / "guitar.probe6k.npy", mmap_mode="r", allow_pickle=False)
    trials = {}
    for label, table, folder in zip(CONDITIONS, (direct, attacks, attacks),
                                    (baseline / "full_windows", lab / "relay/RelayP", relay)):
        trials[label] = condition(table, attacks, folder, label,
                                  probes if label == "final_robot" else None, frets)
    pairs = rows(relay / "与上版同拨对照.csv")
    valid = [r for r in rows(relay / "共同换指对照.csv") if int(r["均可复核"])]
    independent = read(relay / "verified.json")["independent"]
    comparisons = dict(voice_pairs=len(pairs), matched_shifts=len(valid),
                       independent_extra=independent["positive"] - independent["overlap"],
                       pickup_decreases_ge6dB=sum(float(r["变化拾音起音dB"]) <= -6 for r in attacks),
                       string_decreases_ge6dB=sum(float(r["变化弦起音dB"]) <= -6 for r in attacks))
    for name, key, p in (("previous_robot", "原", "上版"), ("final_robot", "新", "本版")):
        comparisons[name] = dict(melody_minus_bass_dB=median(float(x[key + "旋律相对低音dB"]) for x in pairs),
                                 matched_confirmed=sum(int(x[p + "确认"]) for x in valid))
    return dict(schema=1, id=TASK["id"], bars=len(set(x["小节"] for x in attacks)),
                trials=trials, balances=comparisons, onset_with_minor_contact_gaps=partial,
                control=controls, geometry_and_runtime=mechanics(take),
                delivery=release(source, take, relay))


def verify(report):
    """Check the accounting separately from whether the instrument was played well."""
    check(report["id"] == TASK["id"] and report["schema"] == 1 and
          set(report["trials"]) == set(CONDITIONS), "unexpected experiment")

    def numeric(value):
        if isinstance(value, dict):
            return all(numeric(x) for x in value.values())
        return type(value) in (int, float) and math.isfinite(value)

    check(all(numeric(value) for key, value in report.items() if key != "id"),
          "only finite numeric aggregates are allowed")
    for record in report["trials"].values():
        for expected in ("attacks", "fretted", "windows"):
            check(record[expected] == TASK["expected_counts"][expected], "trial count")
        check(0 <= record["attack_ok"] <= record["attacks"]
              and 0 <= record["all_windows_ok"] <= record["attacks"]
              and 0 <= record["internal_ge10ms"] <= record["fretted"]
              and 0 <= record["tail_ge100ms"] <= record["fretted"], "invalid note counts")
        lo = max(0, record["in_tune"] + record["supported"] - record["windows"])
        check(lo <= record["both"] <= min(record["in_tune"], record["supported"])
              <= max(record["in_tune"], record["supported"]) <= record["windows"],
              "impossible window intersection")
        if "shift_groups" in record:
            check(0 <= record["extra_shift_sounds"] <= record["reviewable"]
                  <= record["shift_groups"], "shift denominator")
    a = report["control"]
    t = a["same_string"]
    check(0 <= t["support_overlap"] <= t["new_support"] <= t["planned"] and
          0 <= t["confirmed_before_release"] <= t["planned"], "transfer denominator")
    check(a["previous_force_mismatch"] == a["previous_fret_mismatch"] == 0 and
          0 < a["current_force_mismatch"] <= a["finger_ticks"], "feedback alignment")
    check(report["balances"]["voice_pairs"] == TASK["expected_counts"]["voice_pairs"],
          "pair denominator")
    movie = report["delivery"]
    duration = TASK["duration_s"]
    check(movie["duration_s"] == duration and
          movie["frames"] == duration * TASK["rates_hz"]["video"] and
          movie["pcm_samples"] == duration * TASK["rates_hz"]["audio"] and
          a["steps"] == duration * TASK["rates_hz"]["joints"] and
          0 <= movie["pcm_max_error_lsb"] <= 1, "duration or quantization")
