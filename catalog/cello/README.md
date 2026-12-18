# 大提琴 · Cello

[← 拉弦](../families/bowed.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="大提琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="大提琴 · 侧面"></a>
<br>
<a href="detail-2.png"><img src="detail-2.png" width="62%" alt="大提琴 · 局部特写 1"></a>
</p>

[← 中提琴](../viola/README.md)　·　[低音提琴 →](../double_bass/README.md)

**发声结构**　弓毛 · 弦 · 琴桥 · 琴体

- **声学求解**　`bowed` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`，另传滚转角
- **内部通道**　弓速 `bow_speed_m_s` · 弓力 `bow_force_N` · [全部 17 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/cello/cello.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id cello --dest packs/cello
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/cello/instruments/cello/cello.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play cello --output runs/cello
```

加载后根节点为 `/Instrument`。试奏生成 `runs/cello/cello-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　低行程的倍频占优仍需用弓力和弦速传感数据区分。
