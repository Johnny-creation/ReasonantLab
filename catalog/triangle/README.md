# 三角铁 · Triangle

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="三角铁 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="三角铁 · 侧面"></a>
</p>

[← 小锣](../small_gong/README.md)　·　[响板 →](../castanets/README.md)

**发声结构**　击棒 · 悬挂钢杆 · 空气

- **声学求解**　`ringing` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　击打位置 `arc_fraction` · 捏持力 `pinch_N` · [全部 6 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/triangle/triangle.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id triangle --dest packs/triangle
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/triangle/instruments/triangle/triangle.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play triangle --output runs/triangle
```

加载后根节点为 `/Instrument`。试奏生成 `runs/triangle/triangle-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　48 带改善但粗频带偏差变大，强峰与实录不符。
