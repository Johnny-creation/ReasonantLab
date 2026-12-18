"""Waveform-only instrument descriptors. Coarse string label bounds the search."""
from .six import NAMES,FS
import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks
from functools import lru_cache
F0=440*2**((np.array([40,45,50,55,59,64])-69)/12)
def raw(p):
    fs,x=wavfile.read(p)
    assert fs==FS and x.ndim==1
    return x.astype('d')/(2.**(x.dtype.itemsize*8-1) if x.dtype.kind=='i' else 1.)
def align(x):
    # Sustained departure from silence, at 7% of the peak of the first .22 s
    n=len(x)//24
    r=np.sqrt(np.mean(x[:n*24].reshape(-1,24)**2,axis=1))
    if np.max(r[:440])<1e-9:raise ValueError('silent')
    i=int(np.argmax(r>.07*np.max(r[:440]))*24)
    return x[i:]
def fft(x,start=.055,end=.44):
    y=x[int(start*FS):int(end*FS)]
    w=np.hanning(len(y))
    n=2**int(np.ceil(np.log2(len(y)*3)))
    return np.fft.rfftfreq(n,1/FS),abs(np.fft.rfft(y*w,n))*2/w.sum()
def pitch(x,s,begin=.075,end=.55):
    f,m=fft(x,begin,end)
    hit=np.where((f>F0[s]*.94)&(f<F0[s]*1.06))[0]
    i=hit[np.argmax(m[hit])]
    a,b,c=np.log(m[i-1:i+2]+1e-16)
    return (i+.5*(a-c)/(a-2*b+c))*f[1]
def envelope(x):
    return 10*np.log10(np.mean(x[:FS*2].reshape(40,-1)**2,axis=1)+1e-18)
def spectrum(x,s,begin=.04,end=.42):
    f,m=fft(x,begin,end)
    h=pitch(x,s,.06,min(.52,len(x)/FS))
    harms=np.array([max(m[(abs(f-k*h)<max(h*.18,k*h*.015))]) for k in range(1,13)])
    sel=(f>60)&(f<8000)
    mag=m[sel];freq=f[sel]
    brightness=np.sum(mag*freq)/np.sum(mag)
    bins=2.**np.arange(5.75,13.2,.25)
    bands=np.sqrt(np.histogram(freq,bins,weights=mag**2)[0])
    return h,20*np.log10(1.e-10+harms/np.linalg.norm(harms)),brightness,20*np.log10(bands/np.linalg.norm(bands)+1.e-9)
def descriptors(x,s,short=False):
    y=align(x)
    f,h,c,b=spectrum(y,s)
    z={'pitch':float(f),'harmonics':h,'centroid':float(c),'bands':b}
    if not short:
        e=envelope(y);z.update(envelope=e-e[:4].mean(),decay=float(e[2:6].mean()-e[28:32].mean()))
    return z
