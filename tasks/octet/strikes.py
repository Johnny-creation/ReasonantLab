"""Dominant spectral peak from a short segment of the whole unfiltered instrument stem.
Target pitch only enters after the peak estimate. A ringing prior strike can dominate."""
import json
import numpy as np
from pathlib import Path


def peaks(x, hits, first):
    sr = 48000
    n = 16384
    f = np.fft.rfftfreq(n, 1/sr)
    rows = []
    for j, hit in enumerate(hits):
        if hit['first_ms'] is None:
            rows.append({"event":j, "reason":"no_hit"})
            continue
        t = hit["t"]+hit["first_ms"]*.001
        start = round((t+.012)*sr)
        end = min(start+round(sr*.100), round((hits[j+1]["t"]-.006)*sr) if j+1<len(hits) else len(x))
        y = x[start:end].astype(float)
        if len(y)<.05*sr or not np.isfinite(y).all() or np.max(np.abs(y))<1e-10:
            rows.append({"event":j, "reason":"short_or_silent"})
            continue
        v = np.abs(np.fft.rfft(y*np.hanning(len(y)), n))
        mask = (f>=65)&(f<=8000)&(v>np.roll(v,1))&(v>np.roll(v,-1))
        candidates = np.flatnonzero(mask)
        if not len(candidates):
            rows.append({"event":j,"reason":"no_maximum"})
            continue
        k = candidates[np.argmax(v[candidates])]
        a,b,c = np.log(v[k-1:k+2]+1.e-30)
        peak = (k+.5*(a-c)/(a-2*b+c))*sr/n
        target = 440*2**((first+hit["channel"]-69)/12)
        rows.append(dict(event=j, peak_hz=float(peak), cents=float(1200*np.log2(peak/target))))
    ok=[r for r in rows if "cents" in r]
    return dict(total=len(rows), estimated=len(ok), within_30=sum(abs(v["cents"])<=30 for v in ok),
                median_abs_cents=float(np.median([abs(v["cents"]) for v in ok])), rows=rows)


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parents[2]
    p.add_argument("--traces", type=Path, default=root/"runs/octet/sound/sound")
    p.add_argument("--hits", type=Path, default=root/"reports")
    p.add_argument("--dest", type=Path)
    a=p.parse_args()
    result={}
    for k,n in [("piano",21),("marimba",45)]:
        x=np.load(a.traces/f"{k}.audio.npy",allow_pickle=False)
        info=json.loads((a.hits/f"{k}.verified.json").read_text())
        y=peaks(x,info["notes"],n)
        result[k]=y
        print(k,{key:v for key,v in y.items() if key!="rows"})
    if a.dest:
        a.dest.write_text(json.dumps(result,indent=2,allow_nan=False))
