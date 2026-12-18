"""Read-only probes against the same compiled line layouts as bowed and erhu."""
import ctypes as ct
from functools import lru_cache
import hashlib,platform,subprocess,tempfile
from pathlib import Path
import numpy as np

@lru_cache(None)
def lib():
    base=Path(__file__).resolve().parent
    src=base/'strings7_probe.c'
    tag=hashlib.sha256(platform.platform().encode()+src.read_bytes()+
                (base/'bowed.c').read_bytes()+(base/'erhu.c').read_bytes()).hexdigest()[:24]
    folder=Path.home()/'.cache/resonantlab/native'
    folder.mkdir(exist_ok=True,parents=True)
    out=folder/('strings7_probe_'+tag+'.so')
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=folder) as td:
            tmp=Path(td)/'lib.so'
            subprocess.run(['cc','-std=c99','-O3','-fPIC','-shared',str(src),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(out)
    lib=ct.CDLL(str(out))
    for name in ('plate_fields','string_fields'):
        fn=getattr(lib,name)
        fn.argtypes=[ct.c_void_p,ct.c_int,ct.c_void_p]
        fn.restype=None
    return lib

def observe(g):
    count=len(g.strings)
    disp=np.empty((count,3,65))
    modal=np.empty(len(g.modes))
    lib().string_fields(g._state,count,disp.ctypes.data)
    lib().plate_fields(g._state,count,modal.ctypes.data)
    return disp,modal

def set_travel(b,u,axis=0):
    b.travel+=np.sum(u[:-1,axis]+u[1:,axis])/4800.
    return b.travel
