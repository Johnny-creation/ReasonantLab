# 卡洪鼓 · Cajón

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="卡洪鼓 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="卡洪鼓 · 侧面"></a>
</p>

[← 非洲手鼓](../djembe/README.md)　·　[铃鼓 →](../tambourine/README.md)

**发声结构**　桦木面板 · 响弦 · 箱内空气

- **声学求解**　`wood` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　接触硬度 `hardness` · 响弦间隙 `snare_gap_mm` · [全部 5 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/cajon/cajon.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id cajon --dest packs/cajon
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/cajon/instruments/cajon/cajon.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play cajon --output runs/cajon
```

加载后根节点为 `/Instrument`。试奏生成 `runs/cajon/cajon-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　试验频谱距离缩小但主峰反向偏至 138 Hz，包络距离升高。
