"""Native hand, fret and soundboard simulation entry point."""
from pathlib import Path
import hashlib, tempfile, subprocess, ctypes
import numpy as np
from .recital import mechanical
from .dexkin import LP, RP, LENGTHS,palms_local
from .dexplan import RATE

def kernel():
    p=Path(__file__).with_name('dexcontact.c')
    dest=Path('.cache/resonantlab')/('hands_'+hashlib.sha256(p.read_bytes()).hexdigest()[:16]+'.so')
    dest.parent.mkdir(exist_ok=True,parents=True)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=dest.parent) as d:
            tmp=Path(d)/'kernel.so'
            subprocess.run(['cc','-O3','-ffast-math','-std=c99','-fPIC','-shared',str(p),'-o',str(tmp),'-lm'],check=True)
            tmp.replace(dest)
    k=ctypes.CDLL(str(dest.resolve())).hands
    k.restype=None;k.argtypes=[ctypes.c_int]+[ctypes.c_void_p]*7+[ctypes.c_int]
    return k

def project(palms,actions,rock):
    # Reach limit matches the three-link analytic IK used to generate the filmed hand.
    orig=palms_local(palms,rock)
    for h,rel in enumerate((LP,RP)):
        for f,r in enumerate(rel):
            root=orig[:,h,f+1]
            x=actions[:,h,f,:3]
            d=x-root
            M=LENGTHS[f].sum()
            x[:]=root+d*np.minimum(1,M/np.maximum(np.linalg.norm(d,axis=1),1))[:,None]
    return actions

def play(a,tension=None,mask=0):
    drive=np.ascontiguousarray(a,dtype='float32')
    if drive.ndim!=4 or drive.shape[1:]!=(2,5,5) or not np.isfinite(drive).all():raise ValueError('expected frames x 2 hands x 5 digits x 5 coordinates')
    count=len(drive)-1
    if not 0<count<2**25:raise ValueError('invalid length')
    cfg,body=mechanical(tension)
    pcm=np.zeros((count*20,2),'f')
    state=np.zeros(((count+39)//40,6,44),'f')
    trace=np.zeros((count,6,8),'f')
    reaction=np.zeros((count,2,5),'f')
    kernel()(count,*[x.ctypes.data for x in (drive,cfg,body,pcm,state,trace,reaction)],mask)
    if not all(np.isfinite(x).all() for x in (pcm,state,trace,reaction)):raise FloatingPointError('unstable state')
    return pcm,state,trace,reaction
