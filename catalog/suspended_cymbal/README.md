# 吊镲 · Suspended cymbal

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="吊镲 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="吊镲 · 侧面"></a>
</p>

[← 对镲](../clash_cymbals/README.md)　·　[大锣 →](../gong/README.md)

**发声结构**　吊镲 · 自由外缘 · 蝶形螺母

- **声学求解**　`plateset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　落点半径比 `radial_fraction` · 方位角 `azimuth_rad` · [全部 10 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/suspended_cymbal/suspended_cymbal.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id suspended_cymbal --dest packs/suspended_cymbal
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/suspended_cymbal/instruments/suspended_cymbal/suspended_cymbal.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play suspended_cymbal --output runs/suspended_cymbal
```

加载后根节点为 `/Instrument`。试奏生成 `runs/suspended_cymbal/suspended_cymbal-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　不同部位的高阶模态分布仍不稳定。
