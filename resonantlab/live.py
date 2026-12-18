"""A causal external-mass pick, paired with the same Duplex used in Isaac Sim."""
import math
import numpy as np
from .six import Duplex,NAMES,FS,Setup
from dataclasses import replace
from pathlib import Path
import json

STEP=4800
SETS={'01':(.00077,.0030,.044,1.5),'02':(.00125,.0035,.032,1.),'03':(.00178,.0045,.022,.68)}
def settings(profile=None):
    if profile is None:return Setup(),[.22]*6,[5.]*6
    r=json.loads(Path(profile).read_text()) if not isinstance(profile,dict) else profile
    return Setup(**{k:tuple(v) if isinstance(v,list) else v for k,v in r['setup'].items()}),r['positions'],r['bevel']

class Instrument:
    def __init__(self,profile=None,cfg=None):
        ref,self.positions,self.bevel=settings(profile)
        self.d=Duplex(cfg=cfg or ref)
        self.active=False
        self.index=0
    def pluck(self,name,level='02',position=None,edge=None,fall=None,depth=None):
        idx=NAMES.index(name)
        cutoff,travel,self.rise,ratio=SETS[level]
        self.d.start(name,position if position is not None else self.positions[idx],
              edge if edge is not None else cutoff,4200.,fall if fall is not None else max(1.,ratio*self.bevel[idx]))
        self.start_index=self.index
        self.z=-.0005; self.speed=0.; self.depth=depth if depth is not None else travel
        self.active=True
    def advance(self,nsteps=48,feedback=True,enabled=True):
        d=self.d
        t0=len(d._out)
        while nsteps:
            if not self.active:
                d.block(nsteps*10)
                self.index+=nsteps
                break
            time=(self.index-self.start_index)/STEP
            phase=min(1.,time/self.rise)
            target=(self.depth*.5*(1.-math.cos(math.pi*phase)) if time<.065 else 0.)-.0005
            F=d.step(self.z,self.speed,enabled)
            drive=1600.*(target-self.z)-8.*self.speed
            self.speed+=(drive-F*float(feedback))/(STEP*.008)
            self.z+=self.speed/STEP
            if d.released or time>.083:self.active=False
            self.index+=1;nsteps-=1
        a=np.concatenate(d._out[t0:]);del d._out[t0:]
        return a

def stroke(name,level='02',duration=2.5,profile=None,cfg=None,**kw):
    g=Instrument(profile,cfg)
    g.pluck(name,level,**kw)
    return g.advance(round(duration*STEP))
