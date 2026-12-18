"""Reconstruct measured bridge mobility from the open Mores archive.

Data derived from Robert Mores (2021), https://doi.org/10.5281/zenodo.4604577,
CC BY 4.0. The conversion here uses an exact continuous frequency derivative
for phase and retains the original cosine taper. Original files remain local.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT/".work"/"bridgefit"
OUT = ROOT/"runs"/"bridgefit"
LINK = "https://zenodo.org/records/4604577"
FILES = {
    "qualified_selected_impulses.mat": "8a016fab0b3f086a49b2e740c2588fc61938fd09251aab5314413ea4bab72fb6",
    "Method.pdf": "47736613324a5b1e04a08cd7da7eb825d2b98df4d22d136297f8c53841b060e0",
    "List_of_guitars_description.pdf": "9954c24609d00038f7b7a565cab2362cbe71f4625b6a01fed55beedca8a5be12",
    "List_of_guitars_physical_measures.pdf": "396e6752be5dc52d1711a77e48db3a65371bc0ddc9182e1caed10d0c164e8968",
    "batch_extract_bridge_mobility_archive.m": "6c5af72419eafa0f925a3a35fcb07b63ef7ac2109dc9cf3d62a5fde3a6ecd991",
    "create_fig_archive.m": "d1da8f44736bb322e62a57f93eb82c4642f6a687816d4830f84ca797cd3a9673",
}
# Categories and years are from List_of_guitars_description.pdf.
DEVELOPMENT = (5, 6, 8, 9, 10, 27, 31, 32, 33, 34, 35, 36)
HELD_OUT = (46, 48, 49, 50, 63)
MISSING = (7, 30)
FS = 48000
# Positive integer bins 60:2:1800. Keep the archive's nominal 1 s resolution
# in the calculation but release only a subsampled complex mobility table.
HZ = np.arange(60, 1801, 2)


def verify(download):
    LOCAL.mkdir(parents=True, exist_ok=True)
    for name, checksum in FILES.items():
        path = LOCAL/name
        if not path.exists() and download:
            partial = path.with_suffix(path.suffix+".part")
            subprocess.run(["curl", "--fail", "--show-error", "--location", "--max-time", "420",
                            "-o", str(partial), LINK+"/files/"+name+"?download=1"], check=True)
            if hashlib.sha256(partial.read_bytes()).hexdigest() != checksum:
                raise ValueError(f"integrity failure for {name}")
            partial.replace(path)
        if not path.exists():
            raise FileNotFoundError(f"{path} missing, pass --download to fetch the six public files")
        if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"integrity failure for {name}")


def split(g):
    if g in MISSING:
        return "missing"
    if g in DEVELOPMENT:
        return "classical_2018"
    if g in HELD_OUT:
        return "classical_2019"
    return "other"


def transform(row):
    """1 s per impact. Input order B/C/T, raw channels hammer/T/B.

    Output shape (frequency, sensor in bass/treble order, input in B/C/T).
    """
    x = row[:, :, [0, 2, 1]]
    full_scale_mV = 10000.
    scale = np.array([4.4482/92.90, 9.80665/10.64, 9.80665/10.64])*full_scale_mV
    taper = .5+.5*np.cos(np.pi*np.arange(1, FS+1)/FS)
    spectrum = np.fft.rfft(x*scale*taper[None,:,None], axis=1)[:,HZ,:]
    f = spectrum[:,:,0]
    y = spectrum[:,:,1:] / (2j*np.pi*HZ[None,:,None]*f[:,:,None])
    # Check magnitude consistency with the archived first-difference
    # implementation, which uses a zero appended after differencing.
    df = np.diff(x[:,:,0]*scale[0]*taper, axis=1)*FS
    ref = np.fft.rfft(df, n=FS)[:,HZ]
    deviation_db = 20*np.log10(abs(ref/(2j*np.pi*HZ*f)))
    return (y.transpose(1,2,0), np.max(abs(x[:,:,0]),axis=1)*scale[0],
            np.min(abs(f))/FS, np.max(abs(deviation_db)))


def run(download=False):
    verify(download)
    OUT.mkdir(exist_ok=True)
    raw = loadmat(LOCAL/"qualified_selected_impulses.mat")["qualified_selected_impulses"]
    assert raw.shape == (65, 144000, 6)
    rows = raw.reshape(65,3,FS,6)
    ids, responses, qc = [], [], []
    for i, row in enumerate(rows, 1):
        record = dict(guitar=f"g{i:02d}", split=split(i), all_nan=bool(np.isnan(row).all()),
                      duplicate_instrument="g20" if i==40 else "")
        if i in MISSING:
            assert record["all_nan"]
        else:
            assert np.isfinite(row).all()
            y, force, min_f, df_error = transform(row)
            if not np.isfinite(y).all() or np.max(abs(row[:,:,:3]))>=1.:
                raise ValueError(f"invalid raw record g{i:02d}")
            ids.append(i)
            responses.append(y)
            record.update(bass_N=force[0], center_N=force[1], treble_N=force[2],
                          minimum_force_spectrum_Ns=min_f,
                          max_difference_from_archive_magnitude_dB=df_error)
        qc.append(record)
    with (OUT/"records.csv").open("w",newline="") as file:
        w = csv.DictWriter(file, list(qc[0]))
        w.writeheader()
        w.writerows(qc)
    np.savez_compressed(OUT/"mobility.npz", guitar=np.array(ids), Hz=HZ,
                        velocity_per_force=np.array(responses), sensor=["bass","treble"],
                        hammer=["bass","center","treble"])
    source = dict(title="Archive for the acoustical documentation of classical Spanish guitars, "
                     "flamenco guitars and romantic guitars from private and public collections – bridge mobility",
                  creator="Robert Mores", year=2021, archive=LINK,
                  doi="https://doi.org/10.5281/zenodo.4604577",
                  license="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
                  changes="Selected hammer and accelerometer channels, calibrated SI units, applied "
                          "cosine roll-off and spectral derivative, subsampled complex mobility "
                          "at 2 Hz spacing. Used above measurements for mechanical parameter fitting.",
                  files_sha256=FILES, raw_shape=list(raw.shape), missing=list(MISSING),
                  development=list(DEVELOPMENT), held_out=list(HELD_OUT))
    (OUT/"source.json").write_text(json.dumps(source, indent=2, ensure_ascii=False)+"\n")
    print("usable records",len(ids),"minimum hammer-spectrum magnitude",
          min(r["minimum_force_spectrum_Ns"] for r in qc if not r["all_nan"]))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--download", action="store_true", help="fetch missing public source files")
    run(args.parse_args().download)
