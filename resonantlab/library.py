"""Action-driven instruments. The catalogue is a plan, never a fallback synthesizer."""
from __future__ import annotations
from importlib import import_module
from pathlib import Path
import argparse
import json
import os

import numpy as np

RATE, FS = 2400, 48000
ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT/'catalog.json').read_text(encoding='utf8'))
TYPES = CATALOG['types']
ENGINES = {
    'steel_guitar':'continuum', 'triangle':'ringing',
    'cello':'bowed', 'violin':'bowed', 'grand_piano':'piano',
    'flute':'flutes', 'dizi':'flutes',
    'classical_guitar':'fretted','electric_guitar':'fretted',
    'snare':'drums','timpani':'drums','gong':'drums',
    'clarinet':'reeds','oboe':'reeds','trumpet':'brass','trombone':'brass',
    'sheng':'sheng','yangqin':'yangqin','pipa':'zither', 'guzheng':'zither',
    'harpsichord':'earlykeys','clavichord':'earlykeys',
    'harmonica':'pallet','accordion':'pallet','melodica':'pallet',
    'muyu':'wood','castanets':'wood','cajon':'wood',
    'tubular_bell':'chimes','bianzhong':'chimes','kalimba':'chimes',
    'recorder':'fipple','pipe_organ':'fipple',
    'erhu':'erhu', 'marimba':'mallets', 'maracas':'mallets', 'ocarina':'ocarina',
    'viola':'strings7','double_bass':'strings7','zhonghu':'strings7','gaohu':'strings7','banhu':'strings7',
    'xylophone':'barsbank','glockenspiel':'barsbank','vibraphone':'barsbank',
    'piccolo':'jetpipes','xiao':'jetpipes','panpipes':'jetpipes',
    'ukulele':'courses','zhongruan':'courses','mandolin':'courses','electric_bass':'courses',
    'saxophone':'reedwinds','cor_anglais':'reedwinds','bassoon':'reedwinds','suona':'reedwinds','guanzi':'reedwinds',
    'upright_piano':'upright',
    'small_gong':'plateset','suspended_cymbal':'plateset','clash_cymbals':'plateset','hi_hat':'plateset',
    'guqin':'strings7','harp':'strings7',
    'horn':'lowbrass','tuba':'lowbrass',
    'djembe':'skinset','bass_drum':'skinset','tom_tom':'skinset','tanggu':'skinset','tambourine':'skinset',
    'hulusi':'gourd',
}

PRIMARY=tuple(k for k in ENGINES if TYPES[k]['batch']==1)
ADDITIONS=tuple(k for k in ENGINES if k not in PRIMARY)

def model_path(kind, assets=None):
    if kind not in TYPES:
        raise KeyError(kind)
    root=Path(assets or os.getenv('RESONANTLAB_ASSETS', ROOT.parent/'assets'))
    for ext in ('usdc','usda','usd'):
        p=root/kind/('model.'+ext)
        if p.is_file():
            return p
    raise FileNotFoundError(f'No geometry for {kind} in {root}')

def _engine(kind):
    if kind not in TYPES:
        raise KeyError(kind)
    if kind not in ENGINES:
        raise NotImplementedError(f'{kind} is a catalogue entry only')
    return import_module('.'+ENGINES[kind],__package__)

def info(kind):
    row=TYPES[kind]
    group=CATALOG['mechanisms'][row['group']]
    try:
        asset=str(model_path(kind))
    except FileNotFoundError:
        asset=None
    return dict(id=kind,**row,**group,engine=ENGINES.get(kind),asset=asset,
                measured=False)

def controls(kind):
    module=_engine(kind)
    if kind=='steel_guitar':
        keys=['x_mm','y_mm','z_mm','radius_mm','half_span_mm','friction',
              'stiffness_N_m','loss_Ns_m','face']
        return [f'tool_{j}_{k}' for j in range(16) for k in keys]+[
            f'peg_{j}_rad' for j in range(6)]
    return list(module.controls(kind))

def example(kind,seconds=2.):
    if not 1/RATE<=seconds<=250:
        raise ValueError('duration outside working range')
    module=_engine(kind)
    if kind=='steel_guitar':
        from .gestures import gesture
        return gesture('diagonal',string=0,duration=seconds,travel=-4.,dx=-90.)
    return module.example(kind,seconds=seconds)

class Instrument:
    """One instance owns one physical history. Blocks share a single boundary knot."""
    def __init__(self,kind,**options):
        engine=_engine(kind)
        self.kind=kind
        self.keys=tuple(controls(kind))
        if kind=='steel_guitar':
            options.setdefault('helix',1)
            if options.get('footprint_m')==0.:options.pop('footprint_m')
            if options.pop('pad_mesh',False):
                from .fingertip import Finger
                self.core=Finger(**options)
            elif "solver_hz" in options or "contact_model" in options or "footprint_m" in options:
                if "footprint_m" in options:options.setdefault("contact_model","coupled")
                options.setdefault("solver_hz",96000)
                from .resolution import Refined
                self.core=Refined(**options)
            else:
                self.core=engine.Guitar(**options)
        else:
            self.core=engine.create(kind,**options)
        self.tick=0
        self.end=None

    def reset(self):
        self.core.reset()
        self.tick=0
        self.end=None

    def advance(self,knots,*,roll=None,angles=None):
        u=np.asarray(knots,dtype=np.float64,order='C')
        if (u.ndim!=2 or u.shape[1]!=len(self.keys) or not 2<=len(u)<=600001
                or not np.isfinite(u).all()):
            raise ValueError(f'Expected two or more finite {len(self.keys)}-channel knots')
        if self.end is not None and not np.array_equal(u[0],self.end):
            raise ValueError('Begin with the previous endpoint or explicitly reset')
        if angles is not None and not hasattr(self.core,'skin'):raise ValueError('angles require pad_mesh')
        if roll is not None and ENGINES[self.kind] not in ('continuum','fretted'):
            raise ValueError('roll is only defined for the guitar pick')
        try:
            if self.kind=='steel_guitar':
                # A point cloud sampled at arbitrary block ends is not a fixed-rate
                # signal. Only expose clocked channels in the common interface.
                r=self.core.advance(u,stride=len(u)-1,roll=roll,**({} if angles is None else dict(angles=angles)))
                self.last_strings_mm=r.xyz[-1]
                data=dict(audio=r.audio,reaction=r.force,vibration=r['bridge'],
                          wire=r.trace,body_J=r.body,tap_N=r.tap)
                if r.tool_normal_N is not None:data["tool_normal_N"]=r.tool_normal_N
                if hasattr(self.core,'skin'):
                    data['pad_state']=self.core.skin
                    data['floor_shear_N']=self.core.floor_force
                if r.pick is not None:data["pick"]=r.pick
            else:
                data=self.core.advance(u,**({} if roll is None else {'roll':roll}))
            n=len(u)-1
            if (data['audio'].shape!=(n*(FS//RATE),) or len(data['reaction'])!=n
                or len(data['vibration'])!=n or
                any(not np.isfinite(v).all() for v in data.values())):
                raise FloatingPointError('Nonfinite output or inconsistent clock')
        except FloatingPointError:
            self.reset()
            raise
        self.tick+=n
        self.end=u[-1].copy()
        return data

def create(kind,**options):
    return Instrument(kind,**options)

def export(kind,directory,seconds=2.):
    from scipy.io.wavfile import write
    path=Path(directory)
    path.mkdir(parents=True,exist_ok=True)
    u=example(kind,seconds)
    inst=create(kind)
    data=inst.advance(u)
    np.savez_compressed(path/(kind+'.npz'),control=u,keys=np.array(inst.keys),
                        control_hz=RATE,audio_hz=FS,**data)
    # Audition gain affects only the convenience WAV, never the data archive.
    gain=.82/max(float(np.max(np.abs(data['audio']))),1.e-10)
    write(path/(kind+'.wav'),FS,np.round(data['audio']*(gain*32767)).astype('<i2'))
    return gain

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',nargs='?',choices=['list','all',*TYPES],default='list')
    p.add_argument('--seconds',type=float,default=2.)
    p.add_argument('--out',type=Path,default=Path('runs/library'))
    a=p.parse_args()
    if a.kind=='list':
        for k in TYPES:
            d=info(k)
            print(d['batch'],k,d['name'],d['engine'] or 'planned',
                  'USD' if d['asset'] else '-')
        return
    for k in (ENGINES if a.kind=='all' else [a.kind]):
        gain=export(k,a.out,a.seconds)
        print(k,'wav_gain',gain)

if __name__=='__main__':
    main()
