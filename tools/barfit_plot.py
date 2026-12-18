"""SVG of three held-out cases, using the digitized trace and nominal mic."""
import json
import numpy as np
from tools.barfit_study import OUT, measured, observation

INK, FAINT, DATA, PRED = '#18354b', '#526b7b', '#007970', '#c94d24'


def draw():
    obs = measured()['impacts']
    study = json.loads((OUT/'study.json').read_text())['comparisons']['nominal']['rows']
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1210" height="845" viewBox="0 0 1210 845">',
           '<rect width="1210" height="845" fill="#fff"/>',
           '<g font-family="Arial, PingFang SC, Microsoft YaHei, sans-serif">']

    def text(x, y, word, color=INK, size=14, weight=400, anchor='start'):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '+
                   f'fill="{color}" text-anchor="{anchor}">{word}</text>')

    def line(x1, y1, x2, y2, color, width=1):
        svg.append(f'<path d="M{x1} {y1} L{x2} {y2}" stroke-width="{width}" stroke="{color}"/>')

    def panel(x, y, xs, ys, curves):
        low, high = min(ys), max(ys)
        px = lambda p: x+278*(p-min(xs))/(max(xs)-min(xs))
        py = lambda p: y+121*(high-p)/(high-low)
        for n in ys:
            text(x-10, py(n)+5, str(n), FAINT, anchor='end')
            line(x, py(n), x+278, py(n), '#d7e3e6')
        for n in xs:
            text(px(n), y+143, str(n), FAINT, anchor='middle')
        for i, (abscissa, values) in enumerate(curves):
            color = [DATA, PRED][i]
            pts = [(px(a), py(b)) for a,b in zip(abscissa,values) if min(xs)<=a<=max(xs)]
            path = ' '.join(f'{u:.1f},{v:.1f}' for u,v in pts)
            dash = 'stroke-dasharray="6,4"' if i else ''
            svg.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="2.5" {dash}/>')
            if len(pts) < 20:
                for u,v in pts:
                    svg.append(f'<circle cx="{u:.1f}" cy="{v:.1f}" r="3" fill="{color}"/>')

    text(36, 45, '三角铁实测对照', INK, 27, 650)
    text(36, 74, '三组留出击打，采用标称麦位。冲击按实测冲量约束，余振由结构和辐射模型求解。', FAINT, 16)
    for x, title, color in [(863, '论文测量', DATA), (1030, '模型预测', PRED)]:
        line(x, 38, x+32, 38, color, 3)
        text(x+40, 44, title, color, 16, 600)
    text(166, 119, '冲击力  N', INK, 18, 650)
    text(166, 141, '相对峰值时刻  µs', FAINT)
    text(532, 119, '相对声压包络  dB', INK, 18, 650)
    text(532, 141, '距起振  ms，首窗为 0 dB', FAINT)
    text(895, 119, '最强谱峰  Hz', INK, 18, 650)
    text(895, 141, '频率范围 60–5000 Hz', FAINT)
    with np.load(OUT/'prediction.npz') as prediction:
        for j, (name, metal) in enumerate([('T1B','钢 · B 边'),('T2C','铝 · C 边'),('T3A','大铝件 · A 边')]):
            y = 172+j*203
            row = study[name]
            item = obs[name]
            text(36, y+54, name, INK, 23, 650)
            text(36, y+78, metal, FAINT, 13)
            t, f, _ = observation(item)
            force = prediction['force_N_'+name]
            tz = (np.arange(len(force))-force.argmax())*float(prediction['force_dt_s'])
            panel(166, y, [-70,-35,0,35,70], [-1,0,5,10],
                  [(t*1.e6, f), (tz*1.e6, force)])
            env = [np.asarray(item['negative_peak_Pa']), np.asarray(row['predicted_negative_peak_Pa_proxy'])]
            panel(532, y, [30,90,150,210], [-24,-18,-12,-6,0],
                  [(30+20*np.arange(10),20*np.log10(a/a[0])) for a in env])
            for axis in [0,2500,5000]:
                x = 895+270*axis/5000
                line(x, y, x, y+121, '#d7e3e6')
                text(x, y+143, str(axis), FAINT, anchor='middle')
            for i, (value,color) in enumerate([(row['dominant_observed_Hz'], DATA),
                                              (row['dominant_predicted_Hz'], PRED)]):
                level = y+41+57*i
                end = 895+270*value/5000
                line(895, level, end, level, color, 6)
                text(end, level-10, f'{value:.1f}', color, 15, 600, 'end')
            line(36, y+169, 1180, y+169, '#d7e3e6')
    text(36, 788, '数据取自 Stanciu 等（2022），doi.org/10.3390/app12126275，表 3 和图 5–8，CC BY 4.0。', FAINT)
    text(36, 815, '实测曲线按像素数字化，包络为 20 ms 窗口内的最大负向幅值。没有逐样点录音对照。', FAINT)
    svg.append('</g></svg>')
    (OUT/'holdout.svg').write_text('\n'.join(svg))


if __name__=='__main__':
    draw()
