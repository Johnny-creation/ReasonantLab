"""Optional offline refinement of the same string equations and geometry."""
from functools import lru_cache
import ctypes as ct
import hashlib,platform,tempfile,subprocess
from pathlib import Path
from . import bench, continuum as cg

@lru_cache(None)
def compiled(steps):
    if steps in (40,80,160):return bench.native(False,steps)
    if steps not in (320,640,1280):raise ValueError("invalid internal step count")
    base=bench.DIR
    tag=hashlib.sha256(str((steps,platform.platform(),platform.machine())).encode())
    for f in ('continuum.c','spatial_body.h','lab_sensors.h','peg.h','flexible_pick.h'):
        tag.update((base/f).read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    dst=cache/('fine_'+tag.hexdigest()[:24]+'.so')
    if not dst.is_file():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            src=Path(d)/'instrument.so'
            subprocess.run(['cc','-O3','-std=c99','-shared','-fPIC','-ffp-contract=fast',
               '-DRL_CAPTURE',f'-DRL_STEPS={steps}',str(base/'continuum.c'),'-lm','-o',str(src)],check=True)
            src.replace(dst)
    ref=bench.native(False,160)
    lib=ct.CDLL(str(dst))
    for name in ['guitar_bytes','guitar_init','guitar_helix','guitar_pick','guitar_forces',
              'guitar_run','lab_setup','lab_probe','lab_ir']:
        fun=getattr(lib,name);sig=getattr(ref,name)
        fun.argtypes=sig.argtypes;fun.restype=sig.restype
    return lib

class Refined(bench.StringRig):
    def __init__(self,*,solver_hz=384000,contact_model="split",helix=1,pick=None,tool_contacts=False,footprint_m=0.,**cfg):
        if type(solver_hz)!=int or solver_hz%cg.RATE:raise ValueError('integer multiple of control rate required')
        if helix not in (-1,0,1):raise ValueError('winding direction')
        self.steps=solver_hz//cg.RATE
        self.rate=solver_hz
        self.diagonal=False;self.drive_only=False
        self.cfg=cg.config(**cfg)
        self.helix=int(helix)
        self.tool_contacts=tool_contacts
        self.pick_cfg=None if pick is None else pick.coefficients()
        if contact_model=="coupled":
            from .coupled import native
            self.lib=native("steel_guitar",self.steps,True,footprint_m)
        elif contact_model=="split" and not footprint_m:
            self.lib=compiled(self.steps)
        else:raise ValueError("unknown contact model")
        self.mem=ct.create_string_buffer(self.lib.guitar_bytes())
        self.reset()

