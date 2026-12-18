"""Evaluate independent near-field microphone responses on five held-out guitars.

The measured records are used only in this audit. In particular, no delay,
gain, structural property or microphone coordinate is optimized on these data.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import json

import numpy as np
from scipy.io import loadmat

from resonantlab import bridgefit as b
from . import nearfield as nf
from .bridgefit_source import LOCAL, FILES, HELD_OUT, DEVELOPMENT, FS, HZ
from .bridgefit_train import db

OUT = Path(__file__).resolve().parents[1]/"runs"/"nearfield"
EARLY = np.arange(100,1801,100)
INSTRUMENTS = ("baseline","pooled")
METRICS = ("mae_dB","shape_mae_dB","bias_dB","phase_mae_deg","relative_complex_l2")


def envelope(t):
    """Flat from onset to 8 ms and a raised cosine fall to 11 ms."""
    return .5+.5*np.cos(np.pi*np.clip((t-.008)/.003,0.,1.))


def observe(guitar):
    """Mores ch 1 force, ch 4–6 pressure. Each row is a fresh impact."""
    if guitar.shape!=(3,FS,6) or not np.isfinite(guitar).all() or abs(guitar).max()>=1.:
        raise ValueError("incomplete or clipped source")
    F=guitar[:,:,0]*10000.*4.4482/92.90
    P=guitar[:,:,3:6]*10000./50.
    peak=np.argmax(abs(F),axis=1)
    t=(np.arange(FS)[None,:]-peak[:,None])/FS
    windows=[np.broadcast_to(.5+.5*np.cos(np.pi*np.arange(1,FS+1)/FS),F.shape),
             envelope(t)]
    data=[]
    for taper,f in zip(windows,(HZ,EARLY)):
        force=np.fft.rfft(F*taper,axis=1)[:,f]
        pressure=np.fft.rfft(P*taper[:,:,None],axis=1)[:,f,:]
        if np.min(abs(force))<1.e-10:
            raise ValueError("insufficient hammer spectrum")
        data.append((pressure/force[:,:,None]).transpose(1,2,0))
    return *data,dict(peak_index=peak.tolist(),peak_force_N=np.max(abs(F),axis=1).tolist(),
                      pressure_peak_Pa=np.max(abs(P),axis=1).tolist())


def extract():
    if set(HELD_OUT).intersection(DEVELOPMENT):
        raise ValueError("contaminated split")
    for name,sha in FILES.items():
        path=LOCAL/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError(f"source hash check failed for {name}")
    mat=loadmat(LOCAL/"qualified_selected_impulses.mat")
    rows=mat["qualified_selected_impulses"].reshape(65,3,FS,6)
    full,early,qc=zip(*(observe(rows[i-1]) for i in HELD_OUT))
    record=dict(credit="Robert Mores, 2021",license="CC BY 4.0",
                license_url="https://creativecommons.org/licenses/by/4.0/",
                source="https://doi.org/10.5281/zenodo.4604577",files_sha256=FILES,
                changes="Calibrated channels 1 and 4–6. Two windows, complex pressure/force "
                        "responses and error statistics. No fitted parameter changes.",
                measurement_hz=FS,hammer_mV_per_lbf=92.90,mic_mV_per_Pa=50.,
                preamp_full_scale_mV=10000.,N_per_lbf=4.4482,
                microphones=nf.MIC_NAMES,positions_m=nf.MICROPHONES,hammer=nf.HIT_NAMES,
                qc={f"g{i:02d}":rec for i,rec in zip(HELD_OUT,qc)})
    (OUT/"source.json").write_text(json.dumps(record,indent=2)+"\n")
    np.savez_compressed(OUT/"measured.npz",ids=HELD_OUT,Hz=HZ,early_Hz=EARLY,
                        full=np.array(full),early=np.array(early))
    return np.array(full),np.array(early)


def forecast():
    """All predictions from fixed parameters and a unit input, no measured signals."""
    projection=nf.radiation(HZ)
    receiver=nf.Receiver()
    delays=receiver.paths
    sample=np.arange(delays.shape[1])/b.HZ
    phi=np.exp(-2j*np.pi*HZ[:,None]*sample)
    discrete=(phi@delays.transpose(1,0,2).reshape(len(sample),-1)).reshape(projection.shape)
    n=round(b.HZ*.011)+1
    time=np.arange(n)/b.HZ
    basis=np.exp(-2j*np.pi*EARLY[:,None]*time)*envelope(time)
    results=dict(Hz=HZ,early_Hz=EARLY)
    delay_errors={}
    for name in INSTRUMENTS:
        p=b.parameters(name)
        a=nf.accelerance(HZ,p,sensor_kg=.001)
        pred=projection@a
        delay_errors[name]=float(np.linalg.norm((discrete-projection)@a)/np.linalg.norm(pred))
        snapshots=[]
        for k in range(3):
            receiver.reset()
            acc=nf.impulse(p,k,n,sensor_kg=.001)
            # Pressure response divided by the FFT of a single 1 N sample.
            snapshots.append(basis@receiver.advance(acc))
        results[name+"_full"]=pred
        results[name+"_early"]=np.stack(snapshots,axis=2)
    np.savez_compressed(OUT/"predicted.npz",**results)
    return results,delay_errors


def metrics(pred,ref):
    discrepancy=db(pred)-db(ref)
    bias=np.mean(discrepancy)
    return dict(mae_dB=np.mean(abs(discrepancy)),shape_mae_dB=np.mean(abs(discrepancy-bias)),
                bias_dB=bias,phase_mae_deg=np.mean(abs(np.angle(pred*np.conj(ref))))*180./np.pi,
                relative_complex_l2=np.linalg.norm(pred-ref)/np.linalg.norm(ref))


def rows_for(label,hz,measured,results):
    rows=[]
    for band,mask in (("low",hz<=1000),("high",hz>1000)):
        for g,record in zip(HELD_OUT,measured):
            for mic,loc in enumerate(nf.MIC_NAMES):
                for hit,site in enumerate(nf.HIT_NAMES):
                    row=dict(window=label,band=band,guitar=f"g{g:02d}",microphone=loc,hammer=site)
                    for model in INSTRUMENTS:
                        pred=results[model+"_"+label]
                        vals=metrics(pred[mask,mic,hit],record[mask,mic,hit])
                        row.update({model+"_"+k:v for k,v in vals.items()})
                    row["mae_reduction_dB"]=row["baseline_mae_dB"]-row["pooled_mae_dB"]
                    rows.append(row)
    return rows


def average(rows):
    values={m+"_"+k:np.mean([r[m+"_"+k] for r in rows]) for m in INSTRUMENTS for k in METRICS}
    values["paths"]=len(rows)
    values["mae_improved"]=sum(int(r["mae_reduction_dB"]>0.) for r in rows)
    values["shape_improved"]=sum(int(r["pooled_shape_mae_dB"]<r["baseline_shape_mae_dB"]) for r in rows)
    values["phase_improved"]=sum(int(r["pooled_phase_mae_deg"]<r["baseline_phase_mae_deg"]) for r in rows)
    return values


def csv_out(name,rows):
    with (OUT/name).open("w",newline="") as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run(use_raw=False):
    OUT.mkdir(parents=True,exist_ok=True)
    predicted,delay_errors=forecast()
    if use_raw:
        full,early=extract()
    else:
        with np.load(OUT/"measured.npz",allow_pickle=False) as measured:
            np.testing.assert_array_equal(measured["ids"],HELD_OUT)
            np.testing.assert_array_equal(measured["Hz"],HZ)
            np.testing.assert_array_equal(measured["early_Hz"],EARLY)
            full,early=measured["full"],measured["early"]
    rows=rows_for("full",HZ,full,predicted)+rows_for("early",EARLY,early,predicted)
    csv_out("per_path.csv",rows)
    groups=[]
    checks={}
    for win in ("full","early"):
        for band in ("low","high"):
            subset=[r for r in rows if r["window"]==win and r["band"]==band]
            checks[win+"_"+band]=average(subset)
            for attr in ("guitar","microphone","hammer"):
                for group in sorted({r[attr] for r in subset}):
                    groups.append(dict(window=win,band=band,by=attr,value=group,
                                       **average([r for r in subset if r[attr]==group])))
    csv_out("grouped.csv",groups)
    report=dict(fit_ids=DEVELOPMENT,held_out=HELD_OUT,windows=checks,
                sensor_kg=.001,speed_m_s=nf.SPEED,air_kg_m3=nf.AIR,grid_points=nf.SAMPLES,
                propagation_delay_relative_l2=delay_errors,
                worst_full_mae_change=min((r for r in rows if r["window"]=="full"),
                                          key=lambda v:v["mae_reduction_dB"]))
    files=[b.ROOT/f for f in ["bridgefit.c","bridgefit.json","bridgefit.py","spatial_body.h"]]
    files+=[Path(__file__).parent/f for f in ["nearfield.c","nearfield.py","nearfield_audit.py"]]
    files+=[OUT/"measured.npz",OUT/"predicted.npz"]
    report["sha256"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    text=json.dumps(report,indent=2,allow_nan=False)
    (OUT/"checks.json").write_text(text+"\n")
    print(text)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-raw",action="store_true",help="rebuild the measured table from local verified MAT")
    run(parser.parse_args().from_raw)
