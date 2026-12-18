"""Measurements use only the samples in the exported mono WAV."""
import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks


def write(path, x, fs=48000):
    """Fixed common ADC gain. Fail on clipping instead of normalising each strike."""
    if not np.isfinite(x).all() or abs(x).max()>=1.:
        raise ValueError('Out of ADC range, retain float signal or reduce excitation')
    wavfile.write(path,fs,np.rint(x*2147483647).astype(np.int32))


def read(path):
    fs,data=wavfile.read(path)
    if data.ndim!=1 or data.dtype!=np.int32:
        raise ValueError('Expected mono PCM32')
    return fs,data.astype(float)/2147483647.


def spectrum(x,fs):
    y=x-np.mean(x)
    window=np.hanning(len(y))
    size=2**int(np.ceil(np.log2(len(x)*4)))
    return np.fft.rfftfreq(size,1/fs), 2*abs(np.fft.rfft(y*window,size))/window.sum()


def estimate(freq,mag,band):
    peaks=find_peaks(mag)[0]
    peaks=peaks[(freq[peaks]>band[0]) & (freq[peaks]<band[1])]
    if not len(peaks):
        raise ValueError('Silent signal or no identifiable peak')
    i=peaks[np.argmax(mag[peaks])]
    if mag[i] < max(1.e-9, mag.max()*.001):
        raise ValueError('Peak below confidence floor')
    a,b,c=np.log(np.maximum(mag[i-1:i+2],1.e-14))
    return float(freq[i]+.5*(a-c)/(a-2*b+c)*freq[1])


def cents(freq,reference):
    return float(1200*np.log2(freq/reference))


def measure(path,kind):
    fs,x=read(path)
    peak=float(abs(x).max())
    if peak==0: return {'peak':0.,'silence':True}
    # The predeclared high-string range and the triangle's tracked band are fixed.
    f,m=spectrum(x[int(.25*fs):int(1.75*fs)],fs)
    band=(200,485) if kind=='guitar' else (750,1000)
    h=estimate(f,m,band)
    f2,m2=spectrum(x[int(.10*fs):int(.48*fs)],fs)
    def rms(a,b):
        return float(10*np.log10(np.mean(x[round(fs*a):round(fs*b)]**2)+1e-25))
    result=dict(peak=peak, tracked_hz=h, strongest_hz=estimate(f,m,(40,17500)),
                rms_dbfs=rms(.10,.48),late_dbfs=rms(1.60,1.98),
                centroid_hz=float(np.sum(f2*m2)/np.sum(m2)))
    result['decay_db']=result['rms_dbfs']-result['late_dbfs']
    if kind=='guitar':
        def harmonic(i):
            return m[(f>i*h*.99)&(f<i*h*1.01)].max()
        result['h2_h1_db']=float(20*np.log10(harmonic(2)/harmonic(1)))
    return result
