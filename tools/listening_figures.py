"""Build the README's inline plots from verified, unprocessed CPU experiment output."""
from pathlib import Path
import json, hashlib, math, shutil
import numpy as np
from scipy.io import wavfile
ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT/"docs"/"media"
MEDIA.mkdir(parents=True,exist_ok=True)
def graph(w,h,desc,art):
    return f'<svg xmlns="http://www.w3.org/2000/svg" role="img" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><title>{desc}</title>{art}</svg>\n'
def wordmark():
    # Fixed-end string modes. Each line samples a slightly different phase.
    content = ['<defs><linearGradient id="brass" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#f9e6b7"/><stop offset=".45" stop-color="#e2a464"/><stop offset="1" stop-color="#a96340"/></linearGradient></defs>',
    '<rect width="1200" height="165" rx="3" fill="#1c1919"/>']
    for side in (0,1):
        for j in range(16):
            t = j/15
            points = []
            for x in range(0,351,2):
                u = x/350
                y = 82 + (1-2*side)*((1-u)*(t-.5)*26 + 51*math.sin(math.pi*u)**1.7*math.sin(math.pi*(3*u+t*.93+side*.65)))
                points.append(f'{1200-x if side else x},{y:.2f}')
            content.append(f'<polyline fill="none" stroke="url(#brass)" stroke-width="1.25" opacity="{.5+.5*t:.2f}" points="{" ".join(points)}"/>')
        content.append(f'<circle fill="#f6c487" cx="{850 if side else 350}" cy="82" r="3.2"/>')
    content.append('<text x="600" y="97" fill="#fff5e1" font-family="Georgia,Times New Roman,serif" font-size="78" letter-spacing="-3" text-anchor="middle">Resonant<tspan fill="#efbb83" font-style="italic">Lab</tspan></text>')
    content.append('<text x="602" y="130" fill="#d7b896" font-family="Arial,sans-serif" font-size="13" letter-spacing="4.25" text-anchor="middle">ROBOTICS  /  PHYSICAL ACOUSTICS</text>')
    (MEDIA/'resonantlab.svg').write_text(graph(1200,165,"ResonantLab · Robotics and physical acoustics",''.join(content)))
def render(source,exp,conditions):
    path=source/exp
    data=json.loads((path/'result.json').read_text())
    if not data['passed']:raise ValueError(exp)
    waves=[]
    for k in conditions:
        src=path/(k+'.wav');sr,x=wavfile.read(src)
        if sr!=48000 or len(x)!=96000:raise ValueError(k)
        shutil.copyfile(src,MEDIA/src.name)
        waves.append(x.astype(float))
    # 480 contiguous bins, shared amplitude scale for the two conditions.
    overall=max(abs(np.array(waves)).max(),1e-24)
    out=['<rect width="560" height="216" fill="#201d1d" rx="8"/>']
    for i,(k,x,color) in enumerate(zip(conditions,waves,['#efb574','#89d2c9'])):
        top=13+94*i
        if exp=='string':
            ctrl=str(int(data['controls'][k]['tension']))+' N'
            measured=f"{data['measurements'][k]['tracked_hz']:.2f} Hz"
        else:
            ctrl=f"{data['controls'][k]['speed']:.2f} m/s"
            measured=f"Peak {data['measurements'][k]['peak']:.3f}"
        for pos,anchor,label in [(21,'start',ctrl),(539,'end',measured)]:
            out.append(f'<text x="{pos}" y="{top+18}" text-anchor="{anchor}" fill="{color}" font-size="19" font-weight="500" font-family="Arial,sans-serif">{label}</text>')
        bins=x.reshape(480,-1);lo=bins.min(1)*30/overall;hi=bins.max(1)*30/overall
        yy=top+56
        out.append(f'<path stroke="#6b625a" d="M21 {yy}H539"/>')
        lines=''.join(f'M{21+i*518/479:.2f} {yy-v:.2f}v{v-u:.2f}' for i,(u,v)in enumerate(zip(lo,hi)))
        out.append(f'<path stroke="{color}" stroke-width="1.1" d="{lines}"/>')
    out.append('<path d="M21 105H539" stroke="#48413b"/>')
    (MEDIA/(exp+'.svg')).write_text(graph(560,216,'Two seconds per row, shared amplitude scale · '+exp,''.join(out)))
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=ROOT/'runs/first')
    a=p.parse_args()
    wordmark()
    render(a.source,'string',['pluck','retune'])
    render(a.source,'impact',['soft','strike'])
