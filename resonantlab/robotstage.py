"""Native arm, fret and soundboard simulation entry point."""
from pathlib import Path
import hashlib, tempfile, subprocess, ctypes
import numpy as np
from .recital import mechanical
from .robotplan import RATE

def kernel():
    p=Path(__file__).with_name('robotcontact.c')
    dest=Path('.cache/resonantlab')/('arms_'+hashlib.sha256(p.read_bytes()).hexdigest()[:16]+'.so')
    dest.parent.mkdir(exist_ok=True,parents=True)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=dest.parent) as d:
            tmp=Path(d)/'kernel.so'
            subprocess.run(['cc','-O3','-ffast-math','-std=c99','-fPIC','-shared',str(p),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(dest)
    k=ctypes.CDLL(str(dest.resolve())).actuate
    k.restype=None;k.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*7+[ctypes.c_int]
    return k

def play(a,tension=None,mask=0):
    drive=np.ascontiguousarray(a,dtype='float32')
    if drive.ndim!=3 or drive.shape[1:]!=(13,3) or not np.isfinite(drive).all():raise ValueError('expected frames x 13 actuators x 3 axes')
    count=len(drive)-1
    if not 0<count<2**25:raise ValueError('invalid length')
    cfg,body=mechanical(tension)
    pcm=np.zeros((count*20,2),'f')
    state=np.zeros(((count+39)//40,6,44),'f')
    trace=np.zeros((count,6,8),'f')
    reaction=np.zeros((count,13),'f')
    kernel()(count,*[x.ctypes.data for x in (drive,cfg,body,pcm,state,trace,reaction)],mask)
    if not all(np.isfinite(x).all() for x in (pcm,state,trace,reaction)):raise FloatingPointError('unstable state')
    return pcm,state,trace,reaction
