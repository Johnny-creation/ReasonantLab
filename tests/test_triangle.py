"""Mechanics checks that cannot be demonstrated by listening alone."""
import unittest
from pathlib import Path

import numpy as np

from resonantlab import triangle


class TriangleTest(unittest.TestCase):
    def test_independent_straight_free_beam(self):
        length, diameter, young, density = .18, .010, 200.e9, 7850.
        # cosh(b)*cos(b)=1, b is the first nonzero free-free bending root.
        beta = 4.730040744862704
        freq = (beta / length)**2 * np.sqrt(young / density) * diameter / (8*np.pi)
        nodes = np.zeros((25, 3))
        nodes[:, 0] = np.linspace(0., length, len(nodes))
        omega, _ = triangle._modes(nodes, diameter, young, density)
        np.testing.assert_allclose(omega[6:8] / (2*np.pi), freq, rtol=3.e-6)

    def test_triangle_spatial_and_contact_refinement(self):
        coarse = triangle.simulate(duration=.1)
        fine = triangle.simulate(elements=192, duration=.1)
        finer_time = triangle.simulate(substeps=64, duration=.1)
        np.testing.assert_allclose(coarse['meta']['frequencies_hz'][:7],
                                   fine['meta']['frequencies_hz'][:7], rtol=.0013)
        np.testing.assert_allclose(coarse['meta']['impulse_ns'],
                                   finer_time['meta']['impulse_ns'], rtol=.0001)
        self.assertLess(abs(coarse['meta']['energy_ratio']-1), 2.e-5)
        self.assertGreater(coarse['meta']['elastic_j'], 0.)
        self.assertLess(coarse['meta']['rebound_speed_m_s'], 0.)

    def test_audio_controls_and_silence(self):
        for kw in ({'speed':0.}, {'miss':True}):
            take = triangle.simulate(**kw, duration=.45)
            for k in ('audio', 'displacements', 'force'):
                self.assertFalse(np.any(take[k]))
            with self.assertRaises(ValueError):
                triangle.measure_mode(take['audio'])
        normal = triangle.simulate(duration=.8)
        softer = triangle.simulate(speed=.45, duration=.8)
        other = triangle.simulate(position=.47, duration=.8)
        muted = triangle.simulate(loss=2.5, duration=.8)
        self.assertGreater(np.std(normal['audio']),1.65*np.std(softer['audio']))
        self.assertLess(np.std(muted['audio'][-9000:]),.65*np.std(normal['audio'][-9000:]))
        self.assertLess(abs(triangle.measure_mode(normal['audio']) -
                            triangle.measure_mode(other['audio'])), .05)
        def spectrum(signal):
            data = np.abs(np.fft.rfft(signal*np.hanning(len(signal))))
            return data/np.linalg.norm(data)
        self.assertLess(spectrum(normal['audio']) @ spectrum(other['audio']),.90)

    def test_and_track_real_impact(self):
        result=triangle.simulate(duration=.08, frame_rate=48000)
        onset=round(triangle.IMPACT_TIME*48000)
        self.assertTrue(np.all(result['audio'][:onset+1]==0))
        self.assertGreater(np.max(result['force']), 0.)
        self.assertEqual(result['displacements'].shape,(3840,97,3))
        hit=result['meta']['position']*result['meta']['elements']
        i=int(hit)
        disp=result['displacements']
        center=result['strike_point'] + disp[:,i]*(1-hit+i) + disp[:,i+1]*(hit-i)
        spacing=(center-result['mallet']) @ result['direction']
        penetration=np.maximum(result['meta']['diameter']/2+result['mallet_radius']-spacing,0)
        predicted=result['meta']['hertz_n_m32'] * penetration**1.5
        np.testing.assert_allclose(predicted,result['force'],atol=1.e-7,rtol=.0001)

    def test_audio_feedback_length(self):
        final, history=triangle.tune_length(duration=.65)
        self.assertGreater(len(history),1)
        self.assertLess(abs(history[-1]['error_cents']),.25)
        self.assertGreater(final['meta']['length'],.18)
        self.assertAlmostEqual(triangle.measure_mode(final['audio']),880.,delta=.13)

    def test_asset_alignment_default_and_redesigned(self):
        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest('Optional USD Python bindings unavailable')
        asset=Path(__file__).resolve().parents[1]/'assets'/'triangle.usda'
        for stage,length in [(Usd.Stage.Open(str(asset)),.18),
                             (triangle.export_usd(length=.184292067),.184292067)]:
            self.assertEqual(UsdGeom.GetStageUpAxis(stage),'Z')
            self.assertEqual(UsdGeom.GetStageMetersPerUnit(stage),1.)
            self.assertEqual(str(stage.GetDefaultPrim().GetPath()),'/Triangle')
            r=triangle.simulate(length=length,duration=.08)
            bar=stage.GetPrimAtPath('/Triangle/Bar')
            centers=np.array(bar.GetAttribute('acoustic:centerline').Get())
            points=np.array(bar.GetAttribute('points').Get(),dtype=float).reshape(97,40,3)
            np.testing.assert_allclose(centers,r['nodes'],atol=1.e-8)
            np.testing.assert_allclose(points.mean(axis=1),r['nodes'],atol=1.e-8)
            np.testing.assert_allclose(np.linalg.norm(points-r['nodes'][:,None],axis=2),
                                       .005,atol=1.e-8)
            head=stage.GetPrimAtPath('/Triangle/Beater')
            tip_center=np.array(head.GetAttribute('xformOp:translate').Get())
            np.testing.assert_allclose(tip_center,r['mallet'][0],atol=1.e-8)
            shaft=stage.GetPrimAtPath('/Triangle/Beater/Shaft')
            ends=np.array(shaft.GetAttribute('points').Get(),dtype=float).reshape(2,24,3).mean(axis=1)
            np.testing.assert_allclose(ends[0]-ends[1],r['direction']*.143,atol=1.e-8)


if __name__=='__main__':
    unittest.main()
