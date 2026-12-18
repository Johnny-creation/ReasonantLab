"""Render one synchronized eight-part excerpt for offline inspection (no audio service)."""
from pathlib import Path
from hashlib import sha256
import base64
import json
import argparse
import numpy as np

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source',type=Path,default=root/'runs/octet/sound/sound')
parser.add_argument('--output',type=Path,default=root/'docs/listen.html')
a=parser.parse_args()
meta=json.loads((root/'reports/mix.json').read_text())
assert meta==json.loads((a.source/'mix.json').read_text()) and not meta['preview']
start,seconds,rate=176,8,48000
names={'violin':'小提琴','viola':'中提琴','cello':'大提琴','guitar':'古典吉他','bass':'电贝斯','harp':'竖琴','piano':'钢琴','marimba':'马林巴'}
rows=[]
reference=np.zeros((seconds*rate,2))
rebuilt=reference.copy()
for key,cn in names.items():
    info=meta['stems'][key]
    src=a.source/(key+'.audio.npy')
    assert sha256(src.read_bytes()).hexdigest()==info['audio_sha256']
    wave=np.load(src,allow_pickle=False)[rate*start:rate*(start+seconds)].astype(float)
    gains=np.array(info['relative_gain'])*meta['global_gain']
    reference+=wave[:,None]*gains
    peak=np.max(np.abs(wave))
    assert np.isfinite(peak) and peak>0
    code=np.rint((wave/peak)*32767).astype('<i2')
    # Undo storage scaling at playback. Preserve measured levels and panning.
    stereo=gains*(peak/32767)
    rebuilt+=code[:,None]*stereo
    envelope=np.max(np.abs(wave.reshape(400,-1)),axis=1)
    rows.append(dict(name=cn,key=key,gain=stereo.tolist(),env=np.round(envelope*np.mean(gains),6).tolist(),data=base64.b64encode(code.tobytes()).decode()))
error=np.max(np.abs(reference-rebuilt))
assert error<.0001
template=(root/'tools/listening_room.html').read_text()
a.output.write_text(template.replace('/*@tracks@*/[]',json.dumps(rows,ensure_ascii=False,separators=(',',':'))))
print('Max absolute sample difference after storage',error)
