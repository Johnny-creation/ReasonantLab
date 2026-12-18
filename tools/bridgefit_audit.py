"""Report physical calibration, guitar-level splits and forward checks."""
import csv
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from scipy.io.wavfile import write
from resonantlab import bridgefit as b
from .bridgefit_train import db, driving, records
from .bridgefit_source import DEVELOPMENT, HELD_OUT, OUT, split

PATHS = ("drive", "center", "cross")


def paths(x):
    return driving(x), x[...,1], x[..., [0,1],[2,0]]


def compare(pred, measured):
    magnitude_dB = db(pred)-db(measured)
    phi = np.angle(pred*np.conj(measured))
    return dict(mae_dB=float(np.mean(abs(magnitude_dB))),
                rms_dB=float(np.mean(magnitude_dB**2)**.5),
                mean_phase_deg=float(np.rad2deg(np.mean(abs(phi)))),
                complex_relative_l2=float(np.linalg.norm(pred-measured)/np.linalg.norm(measured)))


def to_csv(name, rows):
    with (OUT/name).open("w",newline="") as file:
        w=csv.DictWriter(file,list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def verify_native(p):
    freq=np.arange(60,1801,2)
    Y=b.Mobility(freq).evaluate(p)
    pulse=np.zeros(b.HZ)
    pulse[0]=1.
    err, rise, tail=[],[],[]
    for site in range(3):
        result=b.force_probe(pulse,site,p)
        v=np.fft.rfft(result[:,:2],axis=0)[freq]
        err.append(abs(Y[:,:,site]-v).max())
        E=result[:,2]
        rise.append(np.maximum(0.,np.diff(E)).max())
        tail.append(E[-1]/E[0])
    return dict(max_abs_difference_m_per_Ns=max(err), max_energy_rise_J=max(rise),
                fraction_of_energy_remaining_1s=max(tail))


def stability(p):
    M,K,C,G,P=b.matrices(p)
    # Verify positivity and h ω < 2 for the 175-degree-of-freedom shell.
    w2=np.linalg.eigvalsh((np.diag(K)+G@G.T)/np.sqrt(M[None,:]*M[:,None]))
    if np.any(C<=0.) or np.any(M<=0.) or np.any(w2<=0.):
        raise AssertionError("passivity")
    active=np.where((p<=b.LOW*1.0001) | (p>=b.HIGH*.9999))[0]
    return dict(lowest_mode_Hz=np.sqrt(w2[0])/(2*np.pi), maximum_omega_dt=np.sqrt(w2[-1])/b.HZ,
                bound_count=len(active), bound_fields=" ".join(b.FIELDS[i] for i in active))


def outcomes(ids,f,Y):
    model=b.Mobility(f)
    fixed = {key:model.evaluate(b.parameters(key),sensor_kg=.001)
             for key in ("baseline","pooled")}
    estimates, checks = [],[]
    # These scores use the population fit only. No target-side information
    # from a held-out individual profile may enter the pooled prediction.
    for g,row in zip(ids,Y):
        profile=f"g{g:02d}"
        p=b.parameters(profile)
        checks.append(dict(guitar=profile,**stability(p)))
        pred = {**fixed,"individual":model.evaluate(p,sensor_kg=.001)}
        for key,forecast in pred.items():
            for band,mask in [("60-1000",f<=1000),("1002-1800",f>1000)]:
                for path,cal,actual in zip(PATHS,paths(forecast[mask]),paths(row[mask])):
                    estimates.append(dict(guitar=profile,split=split(g),model=key,
                                          band_Hz=band,path=path,**compare(cal,actual)))
    checks.append(dict(guitar="pooled",**stability(b.parameters())))
    to_csv("per_guitar.csv",estimates)
    to_csv("stability.csv",checks)
    summaries=[]
    for group in ("classical_2018","classical_2019","other"):
        for key in ("baseline","pooled","individual"):
            for band in ("60-1000","1002-1800"):
                for path in PATHS:
                    sub = [r for r in estimates if
                           (r["split"],r["model"],r["band_Hz"],r["path"])==(group,key,band,path)]
                    summaries.append(dict(split=group,records=len(sub),model=key,band_Hz=band,path=path,
                                         **{k:np.mean([r[k] for r in sub]) for k in list(sub[0])[5:]}))
    to_csv("summary.csv",summaries)
    # Retain each held-out guitar. Frequency bins are not independent trials.
    by_path={}
    for path in PATHS:
        def scores(key):
            return np.array([v["mae_dB"] for v in estimates if v["split"]=="classical_2019" and
                             v["model"]==key and v["band_Hz"]=="60-1000" and v["path"]==path])
        baseline,pooled=scores("baseline"),scores("pooled")
        gain=baseline-pooled
        by_path[path]=dict(baseline_mae_dB=baseline.mean(),pooled_mae_dB=pooled.mean(),
                           improved_records=int(np.sum(gain>0)),gain_by_guitar_dB=gain.tolist())
    # g20 and g40 are repeated observations of the same instrument, not
    # independent instruments. Quantify the observed inter-session difference.
    one,two=[Y[ids==g][0,f<=1000] for g in (20,40)]
    diff=compare(driving(one),driving(two))
    return dict(primary_60_to_1000_Hz=by_path,
                same_instrument_g20_g40_drive_difference=diff,
                maximum_shell_omega_dt=max(x["maximum_omega_dt"] for x in checks),
                pooled_shell=checks[-1])


def play():
    kind=b.fretted.NY
    u=b.fretted.example(kind,1.2)
    inputs={"control":u}
    result={}
    picks={}
    for key in ["baseline","pooled","g34","g46"]:
        inst=b.create(profile=key)
        start=time.perf_counter()
        r=inst.advance(u)
        wall=time.perf_counter()-start
        inst.reset()
        a,c=inst.advance(u[:402]),inst.advance(u[401:])
        delta=max(float(abs(r[k]-np.concatenate([a[k],c[k]])).max()) for k in r)
        if not np.isfinite(delta) or delta!=0.:
            raise AssertionError("discontinuous stream")
        inst.reset()
        miss=inst.advance(np.zeros((301,u.shape[1])))
        af=r["audio"].astype(float)
        if abs(af).max()>=1.:
            raise AssertionError("example exceeds fixed output range")
        write(OUT/(key+".wav"),48000,np.rint(af*32767).astype("<i2"))
        inputs[key+"_bridge_m"]=r["vibration"]
        inputs[key+"_body_J"]=r["body_J"]
        inputs[key+"_force_N"]=r["reaction"]
        picks[key]=r
        result[key]=dict(duration_s=1.2,warm_elapsed_s=wall,block_max_abs=delta,
                         rest_peak=float(abs(miss["audio"]).max()),output_peak=float(abs(af).max()),
                         body_peak_J=float(r["body_J"].max()))
    np.savez_compressed(OUT/"play.npz",**inputs)
    a,c=picks["baseline"],picks["pooled"]
    delta={k:float(np.linalg.norm(a[k]-c[k])/np.linalg.norm(a[k]))
           for k in ("audio","vibration","reaction","body_J")}
    return dict(cases=result,relative_change_for_same_control=delta)


def run():
    ids, hz, y=records()
    report=dict(usable_records=len(ids), classical_2018=DEVELOPMENT,classical_2019=HELD_OUT)
    report.update(outcomes(ids,hz,y))
    report["native_probe"]=verify_native(b.parameters())
    report["forward_play"]=play()
    report["sha256"]={file.name:hashlib.sha256(file.read_bytes()).hexdigest()
                      for file in [b.ROOT/x for x in ("bridgefit.c","bridgefit.py","bridgefit.json",
                                                        "spatial_body.h","continuum.c")]+[OUT/"mobility.npz"]}
    text=json.dumps(report,indent=2)
    (OUT/"checks.json").write_text(text+"\n")
    print(text)


if __name__=="__main__":
    run()
