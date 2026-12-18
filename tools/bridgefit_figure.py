"""Render measured and inferred mechanical mobility without remote assets."""
import csv
import json
import numpy as np
from resonantlab import bridgefit as b
from .bridgefit_train import db, driving, records
from .bridgefit_source import HELD_OUT, OUT

NAVY, GRAY, TEAL, AMBER = "#1b3347", "#536c7c", "#006d68", "#b85c25"


def main():
    info=json.loads((OUT/"checks.json").read_text())
    ids,f,y=records()
    target=driving(y[np.isin(ids,HELD_OUT)])
    curves=db(target).mean(2)
    lo,mid,hi=np.percentile(curves,[0,50,100],axis=0)
    model=b.Mobility(f)
    base,pred=[db(driving(model.evaluate(b.parameters(k),sensor_kg=.001))).mean(1)
               for k in ("baseline","pooled")]
    with (OUT/"per_guitar.csv").open() as fd:
        scores={(r["guitar"],r["model"],r["path"]):float(r["mae_dB"])
                for r in csv.DictReader(fd) if r["band_Hz"]=="60-1000"}
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="965" '
         'font-family="system-ui, sans-serif" viewBox="0 0 1440 965">',
         '<rect width="1440" height="965" fill="#fff"/>']

    def text(x,y,value,size=17,color=NAVY,weight=400,align="start"):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-weight="{weight}" '
                   f'font-size="{size}" text-anchor="{align}">{value}</text>')

    def line(x,y,a,d,color="#ced9df",width=1):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{a}" y2="{d}" stroke="{color}" stroke-width="{width}"/>')

    def axis(hz):
        return 108+1275*np.log(hz/60.)/np.log(1800./60.)

    def points(freq,signal):
        return " ".join(f"{x:.2f},{139-y*5.8:.2f}" for x,y in zip(axis(freq),signal))

    text(48,48,"古典吉他琴桥导纳   /   五把整琴留出检验",31,NAVY,650)
    text(48,86,"仅使用 2018 年 12 条西班牙古典吉他记录估计共同参数。各琴两侧驱动点取 dB 均值。",18,GRAY)
    for x,color,label in ((815,NAVY,"实测中位数"),(1012,AMBER,"原模型"),(1174,TEAL,"估计参数模型")):
        line(x,43,x+32,43,color,3)
        text(x+40,50,label,18,color,550)
    text(49,124,"幅度  dB re 1 m/(N·s)",16,GRAY)
    text(1384,124,"浅色带为五把琴的实测范围",16,GRAY,400,"end")
    at=axis(1000.)
    svg.append(f'<rect x="{at}" y="139" width="{1383-at}" height="348" fill="#fbf0df"/>')
    for v in range(0,-61,-10):
        z=139-v*5.8
        line(108,z,1383,z)
        text(93,z+5,v,15,GRAY,400,"end")
    for hz in (60,80,100,130,160,200,250,315,400,500,630,800,1000,1300,1800):
        x=axis(hz)
        line(x,139,x,487)
        text(x,510,hz,15,GRAY,400,"middle")
    text((at+1383)/2,164,"未拟合频段",15,AMBER,500,"middle")
    svg.append(f'<polygon fill="#b7ced9" opacity=".58" points="{points(f,lo)} {points(f[::-1],hi[::-1])}"/>')
    for color,vals,w in ((AMBER,base,1.9),(NAVY,mid,2.1),(TEAL,pred,3.1)):
        svg.append(f'<polyline points="{points(f,vals)}" fill="none" '
                   f'stroke="{color}" stroke-width="{w}" stroke-linejoin="round"/>')
    text(740,538,"频率  Hz",17,GRAY,400,"middle")
    text(48,584,"逐琴幅值平均绝对误差",24,NAVY,650)
    text(1383,584,"60–1000 Hz    ·    向左为误差减小",17,GRAY,400,"end")
    for col,(path,title) in enumerate((("drive","驱动点"),("center","中央敲击"),("cross","跨侧传递"))):
        x=112+457*col
        data=info["primary_60_to_1000_Hz"][path]
        text(x,624,title,20,NAVY,600)
        value=f'{data["baseline_mae_dB"]:.2f} → {data["pooled_mae_dB"]:.2f} dB'
        text(x+348,624,value,18,TEAL,550,"end")
        for tick in range(0,16,3):
            line(x+23*tick,643,x+23*tick,847)
            text(x+23*tick,869,tick,15,GRAY,400,"middle")
        for i,g in enumerate(HELD_OUT):
            name=f"g{g:02d}"
            z=665+i*40
            text(x-16,z+5,name,16,GRAY,500,"end")
            one,two=[scores[name,k,path] for k in ("baseline","pooled")]
            line(x+one*23,z,x+two*23,z,"#95aeb7",3)
            for color,v in ((AMBER,one),(TEAL,two)):
                svg.append(f'<circle cx="{x+v*23}" cy="{z}" r="5.7" fill="{color}"/>')
    text(48,910,"图中比较琴桥速度与敲击力之比。1002–1800 Hz 跨侧相位平均误差由 63.7° 增至 94.8°。参数用于等效模型。",16,GRAY)
    text(48,942,"实测数据由 Robert Mores 提供  ·  DOI 10.5281/zenodo.4604577  ·  CC BY 4.0  ·  本图重新换算单位、计算导纳及留出误差。",15,GRAY)
    svg.append("</svg>")
    (OUT/"comparison.svg").write_text("\n".join(svg))


if __name__=="__main__":
    main()
