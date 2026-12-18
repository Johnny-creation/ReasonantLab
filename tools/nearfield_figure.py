"""Build a 3 by 3 holdout-path comparison from the published run tables."""
import csv
import json
import numpy as np
from .nearfield_audit import OUT
from .bridgefit_train import db
from .nearfield import HIT_NAMES,MIC_NAMES

NAVY,GRAY,TEAL,RED="#1b3347","#536c7c","#006d68","#af411c"


def main():
    info=json.loads((OUT/"checks.json").read_text())
    with (OUT/"per_path.csv").open() as fp:
        reduction={(v["band"],v["guitar"],v["microphone"],v["hammer"]):float(v["mae_reduction_dB"])
                   for v in csv.DictReader(fp) if v["window"]=="full"}
    target=info["worst_full_mae_change"]
    mic=MIC_NAMES.index(target["microphone"])
    hit=HIT_NAMES.index(target["hammer"])
    with np.load(OUT/"measured.npz") as data:
        ix=list(data["ids"]).index(int(target["guitar"][1:]))
        observed=db(data["full"][ix,:,mic,hit])
        freq=data["Hz"]
    with np.load(OUT/"predicted.npz") as data:
        old=db(data["baseline_full"][:,mic,hit])
        fit=db(data["pooled_full"][:,mic,hit])
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="932" '
         'font-family="system-ui,sans-serif" viewBox="0 0 1440 932">',
         '<rect width="1440" height="932" fill="#fff"/>']

    def text(x,y,value,size=17,color=NAVY,weight=400,align="start"):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-weight="{weight}" '
                   f'font-size="{size}" text-anchor="{align}">{value}</text>')

    def line(x,y,a,d,color="#ced9df",width=1):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{a}" y2="{d}" stroke="{color}" stroke-width="{width}"/>')

    text(48,48,"古典吉他   /   五把留出琴的近场声压预测",31,NAVY,650)
    text(48,85,"各格为幅值平均绝对误差的减少量，单位 dB。正值表示误差降低，负值表示误差增加。",18,GRAY)
    text(1385,48,"机械参数固定   ·   麦克风未参与拟合",18,TEAL,550,"end")
    for col,(band,title) in enumerate((("low","60–1000 Hz"),("high","1002–1800 Hz"))):
        x=109+692*col
        d=info["windows"]["full_"+band]
        text(x,132,title,21,NAVY,650)
        text(x+576,132,f'{d["baseline_mae_dB"]:.2f} → {d["pooled_mae_dB"]:.2f} dB     '
             f'{d["mae_improved"]} / 45 路改善',18,TEAL,550,"end")
        for i,label in enumerate(("上部麦克风","高音侧麦克风","低音侧麦克风")):
            text(x+96+192*i,172,label,17,GRAY,550,"middle")
            for j,site in enumerate(("低","中","高")):
                text(x+32+192*i+64*j,200,site,15,GRAY,400,"middle")
        for j,g in enumerate(info["held_out"]):
            y=214+43*j
            text(x-12,y+26,f"g{g:02d}",16,GRAY,500,"end")
            for i,loc in enumerate(MIC_NAMES):
                for k,site in enumerate(HIT_NAMES):
                    n=reduction[band,f"g{g:02d}",loc,site]
                    tint="#d1e6e2" if n<2 else "#86c8bd" if n<4 else "#438e88" if n<6 else TEAL
                    color=NAVY if n<4 else "#fff"
                    if n<0:
                        tint,color="#f9d6c4",RED
                    x0=x+192*i+64*k
                    svg.append(f'<rect x="{x0}" y="{y}" width="61" height="40" fill="{tint}"/>')
                    text(x0+30,y+26,f"{n:+.2f}",15,color,550,"middle")
    text(48,454,"低、中、高指琴桥上的低音侧、中央和高音侧敲击位置。每条传递路径取独立误差。",16,GRAY)
    text(48,505,"误差增幅最大的路径   /   g48 高音侧敲击与高音侧麦克风",21,NAVY,650)
    for x,label,color in [(882,"实测",NAVY),(1018,"原模型",RED),(1177,"共同参数模型",TEAL)]:
        line(x,499,x+32,499,color,3)
        text(x+42,505,label,17,color,550)
    text(48,540,"幅度  dB re 1 Pa/N",16,GRAY)
    text(1383,540,"60–1000 Hz 幅值误差从 6.16 增至 6.45 dB",16,RED,500,"end")

    def x_axis(f):
        return 110+1270*np.log(f/60.)/np.log(30.)

    for v in (-30,-20,-10,0,10,20):
        y=660-4.2*v
        line(110,y,1380,y)
        text(97,y+5,v,15,GRAY,400,"end")
    for f in (60,80,100,130,160,200,250,315,400,500,630,800,1000,1300,1800):
        x=x_axis(f)
        line(x,555,x,807)
        text(x,830,f,15,GRAY,400,"middle")
    for y,color,w in ((observed,NAVY,1.8),(old,RED,1.6),(fit,TEAL,2.8)):
        pts=" ".join(f"{x:.2f},{660-4.2*v:.2f}" for x,v in zip(x_axis(freq),y))
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{w}"/>')
    text(740,859,"频率  Hz",17,GRAY,400,"middle")
    text(48,900,"Robert Mores 2021   ·   DOI 10.5281/zenodo.4604577   ·   CC BY 4.0   ·   本图重新计算 1 秒窗声压与力之比及逐路径误差。",16,GRAY)
    svg.append("</svg>")
    (OUT/"comparison.svg").write_text("\n".join(svg))


if __name__=="__main__":
    main()
