"""Memory and native build utilities shared by the percussion banks."""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import hashlib,platform,subprocess,tempfile
import numpy as np

ROOT=Path(__file__).resolve().parent
RATE=2400
FS=48000

@lru_cache(None)
def native(name):
    src=ROOT/(name+'.c')
    key=hashlib.sha256((platform.machine()+platform.platform()).encode()+src.read_bytes()).hexdigest()
    folder=Path.home()/'.cache'/'resonantlab'/'native'
    folder.mkdir(exist_ok=True,parents=True)
    file=folder/(name+'_'+key[:24]+'.so')
    if not file.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            out=Path(tmp)/(name+'.so')
            subprocess.run(['cc','-O3','-std=c99','-fPIC','-shared',str(src),'-o',str(out),'-lm'],check=True)
            out.replace(file)
    lib=ct.CDLL(str(file))
    lib.step.argtypes=[ct.c_int]+[ct.c_void_p]*8
    lib.step.restype=ct.c_int
    return lib

@lru_cache(None)
def load(name,kind):
    with np.load(ROOT/f'{name}_{kind}.npz',allow_pickle=False) as f:
        b={k:f[k] for k in f.files}
    for v in b.values():v.setflags(write=False)
    return b

def ramp(t,at,d):
    return .5-.5*np.cos(np.pi*np.clip((t-at)/d,0.,1.))

def params_ok(panel,values):
    if len(values)!=5 or any(not row[2]<=v<=row[3] for row,v in zip(panel[3],values)):
        raise ValueError('outside panel range')

class Streams:
    def start(self,which,arrays,sizes,statedim,outdim,low,high):
        self.lib=native(which)
        self.arr=tuple(np.ascontiguousarray(a,dtype=np.float64) for a in arrays)
        if len(self.arr)!=4 or len(sizes)!=4 or any(a.size!=n or not np.isfinite(a).all() for a,n in zip(self.arr,sizes)):
            raise ValueError('invalid reduction shape')
        self.state=np.zeros(statedim)
        self.low=np.array(low)
        self.high=np.array(high)
        self.outdim=outdim
    def reset(self):
        self.state.fill(0.)
    def snapshot(self):
        return self.arr,self.state.copy()
    def restore(self,checkpoint):
        if checkpoint[0] is not self.arr:raise ValueError('checkpoint belongs to another tool')
        self.state[:]=checkpoint[1]
    def run(self,u):
        u=np.ascontiguousarray(u,dtype=float)
        if (u.ndim!=2 or not 2<=len(u)<=600001 or u.shape[1]!=len(self.low) or not np.isfinite(u).all() or
            np.any(u.min(0)<self.low) or np.any(u.max(0)>self.high)):
            raise ValueError('gesture outside controls')
        n=len(u)-1
        a=np.empty(n*20)
        z=np.empty((n,self.outdim))
        e=self.lib.step(n,*(v.ctypes.data for v in (u,*self.arr,self.state,a,z)))
        if e or not np.isfinite(z).all() or not np.isfinite(a).all():
            self.reset()
            raise FloatingPointError('instrument outside numerical range')
        return a,z
