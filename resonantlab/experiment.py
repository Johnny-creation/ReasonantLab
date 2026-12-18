"""Regenerate all first-stage sound files, CSV and a parameter/measurement ledger."""
from dataclasses import replace
from pathlib import Path
import argparse
import csv
import hashlib
import json
import math

import numpy as np
from . import guitar, triangle
from .meter import write, measure, cents


def run(out,trace=None):
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    cases={}
    def take(name,kind,**params):
        solver=guitar if kind=='guitar' else triangle
        take=solver.simulate(**params)
        file=out/(name+'.wav')
        write(file,take['audio'],take['sample_rate'])
        stats=measure(file,kind)
        cases[name]={'instrument':kind,'meta':take['meta'],'measured':stats,
                     'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
        return stats

    def wire(name,**kw):
        return take('g_'+name,'guitar',**kw)
    def bar(name,**kw):
        return take('t_'+name,'triangle',**kw)
    for newtons in (82,92,104,112,118):
        wire('tension_'+str(newtons),tension=newtons)
    for name,force in [('soft',.375),('hard',1.5),('silent',0.)]:
        wire(name,force=force)
    for name,position in [('close',.09),('mid',.5),('third',1/3)]:
        wire(name,position=position)
    for name,value in [('dry',2.),('sustain',.65)]:
        wire(name,guitar=replace(guitar.Guitar(),loss_scale=value))
    wire('smaller_air_volume',guitar=replace(guitar.Guitar(),cavity_m3=.011))
    wire('fine',guitar=replace(guitar.Guitar(),string_modes=44,top_order=8))
    bar('normal')
    bar('soft',speed=.45)
    bar('hard',speed=1.35)
    bar('alternate',position=.47)
    bar('miss',miss=True)
    bar('muted',loss=2.5)
    bar('fine',elements=144)
    if trace:
        data=json.loads(Path(trace).read_text())
        for name,ev in data['runs'].items():
            wire('isaac_'+name,position=ev['position'],load=(ev['time_s'],ev['force_N']),tension=ev['tension_N'])
    # Targets first enter here, after WAV acquisition and spectral analysis.
    def tune(key,start,target,power,render,param):
        value=start;history=[]
        for i in range(7):
            name=f'tune_{i}'
            obs=render(name,**{param:value})
            err=cents(obs['tracked_hz'],target)
            history.append({'take':key+'_'+name,param:value,'hz':obs['tracked_hz'],'error_cents':err})
            if abs(err)<.25: break
            value*=float(np.clip((target/obs['tracked_hz'])**power,.75,1.25))
        return {'reference_hz':target,'history':history,'converged':abs(err)<.25}
    tuning={'guitar':tune('g',92.,440*2**(-5/12),2,wire,'tension'),
            'triangle':tune('t',.18,880.,-.5,bar,'length')}
    tension=tuning['guitar']['history'][-1]['tension']
    length=tuning['triangle']['history'][-1]['length']
    wire('tuned_fine',guitar=replace(guitar.Guitar(),tension=tension,string_modes=44,top_order=8))
    bar('tuned_fine',length=length,elements=192)
    triangle.export_usd(str(out/'tuned_triangle.usda'),length=length)
    summary={'format':'mono PCM32, 48000 Hz; one scale per sensor, no take normalization',
             'tuning':tuning,'cases':cases}
    (out/'measurements.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
    keys=['name','tracked_hz','strongest_hz','rms_dbfs','late_dbfs','decay_db','centroid_hz','h2_h1_db','peak','silence']
    with (out/'measurements.csv').open('w',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=keys)
        writer.writeheader()
        for name,case in cases.items():writer.writerow(dict(name=name,**case['measured']))
    print(json.dumps(tuning,indent=1))
    return summary


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',default='runs/demo')
    cli.add_argument('--isaac',type=Path)
    args=cli.parse_args()
    run(args.out,args.isaac)
