"""Checks use synthetic signals and anonymous aggregates only."""
import unittest

import numpy as np

from tasks.solo.verifier import HERE, fundamental, onset_probe, read, verify


class SoloTest(unittest.TestCase):
    def test_no_private_fields(self):
        report = read(HERE / "summary.json")
        report["private"] = ["track", "notes"]
        with self.assertRaisesRegex(ValueError, "numeric aggregates"):
            verify(report)

    def test_denominators(self):
        report = read(HERE / "summary.json")
        verify(report)
        record = report["trials"]["final_robot"]
        record["both"] = record["supported"] + 1
        with self.assertRaisesRegex(ValueError, "intersection"):
            verify(report)

    def test_feedback_index(self):
        report = read(HERE / "summary.json")
        control = report["control"]
        control["previous_force_mismatch"] = control["current_force_mismatch"]
        with self.assertRaisesRegex(ValueError, "feedback"):
            verify(report)

    def test_pitch_without_target(self):
        t = np.arange(876) / 6000
        for f in (106.4, 231.1, 376.2):
            x = np.sin(2 * np.pi * f * t) + .45 * np.sin(4 * np.pi * f * t)
            self.assertAlmostEqual(fundamental(x), f, delta=.05)
        with self.assertRaises(ValueError):
            fundamental(np.zeros(len(t)))

    def test_contact_limit(self):
        forces = np.zeros((1000, 6))
        forces[480, 0] = .6
        fret = np.full(forces.shape, 4)
        note = dict(attack=1, string="6", fret="4", time_s=".2", strict_contact="1",
                    short_lost_bins="2", peak_N=".6", both="1", cents="0")
        event = {"弦": "6", "品": "4", "起音秒": ".2", "本版接触与起音": "1", "本版音分偏差": "0"}
        fret[540:542, 0] = 3
        self.assertEqual(onset_probe([note], [event], forces, fret), 1)
        fret[542, 0] = 3
        with self.assertRaises(ValueError):
            onset_probe([note], [event], forces, fret)


if __name__ == "__main__":
    unittest.main()
