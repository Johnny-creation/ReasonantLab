from dataclasses import replace
import math
import numpy as np
import pytest
from resonantlab import guitar, meter

def test_reciprocity_and_equilibrium():
    g=guitar.Guitar()
    k,mu,coupling,area,w,basis,loss=guitar.system(g)
    assert (w>0).all() and (loss>0).all()
    # Static compliance of the moving saddle and plate, by modal superposition.
    # Check independent relative string displacement against a point force
    # on a flexible fixed-ended wire (stiffness & truncation reduce the value).
    x=.22
    force=coupling*(1-x)
    force[:len(k)]=np.sin(k*x*g.scale)
    u=basis@((force@basis)/w**2)
    compliance=(force-(1-x)*coupling)@u
    assert .96 < compliance/(g.scale*x*(1-x)/g.tension) < 1.
    assert abs(coupling@u)>1e-7
    assert np.isclose(area@u,force@(basis@((area@basis)/w**2)),rtol=1.e-9,atol=1.e-16)
    r=guitar.simulate(duration=.18,frame_rate=4800)
    assert np.allclose(r['displacements'][:,0],r['bridge'])
    assert abs(r['displacements'][:,-1]).max()<1.e-12

def test_load_control_and_silence(tmp_path):
    a=guitar.simulate(force=0.,duration=.2)
    assert not any(a['audio']) and not a['displacements'].any()
    a=guitar.simulate(force=.375,duration=.2)
    b=guitar.simulate(force=.75,duration=.2)
    assert np.allclose(2*a['audio'],b['audio'])
    assert np.max(abs(b['bridge']))>0
    assert np.max(abs(b['audio'][:1200]))==0
    assert np.max(abs(b['audio'][4800:]))>0 and np.max(abs(b['force'][4800:]))==0
    c=guitar.simulate(duration=.2,load=(np.arange(len(a['force']))/48000,a['force']))
    np.testing.assert_array_equal(c['audio'],a['audio'])
    with pytest.raises(ValueError):meter.write(tmp_path/'hot.wav',np.array([1.03]))

def test_wav_observer_and_refinement(tmp_path):
    p=tmp_path/'anonymous.wav'
    def observe(**kw):
        r=guitar.simulate(**kw)
        meter.write(p,r['audio'])
        return meter.measure(p,'guitar')
    lo,hi=observe(tension=82),observe(tension=118)
    assert abs((hi['tracked_hz']/lo['tracked_hz'])/math.sqrt(118/82)-1)<.005
    near,middle=observe(position=.09),observe(position=.50)
    assert near['centroid_hz']>middle['centroid_hz']+300
    assert near['h2_h1_db']>middle['h2_h1_db']+25
    fine=observe(guitar=replace(guitar.Guitar(),string_modes=44,top_order=8))
    assert abs(meter.cents(near['tracked_hz'],fine['tracked_hz']))<.10

def test_instrument_sensitivity(tmp_path):
    r=guitar.simulate(duration=.2)
    small=guitar.simulate(guitar=replace(guitar.Guitar(),cavity_m3=.011),duration=.2)
    assert np.linalg.norm(small['audio']-r['audio'])>np.linalg.norm(r['audio'])*.05
    with pytest.raises(ValueError): guitar.simulate(tension=-5)
    with pytest.raises(ValueError): guitar.simulate(position=0.)
