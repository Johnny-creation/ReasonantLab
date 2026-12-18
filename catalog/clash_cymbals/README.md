# 对镲 · Clash cymbals

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="对镲 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="对镲 · 侧面"></a>
</p>

[← 踩镲](../hi_hat/README.md)　·　[吊镲 →](../suspended_cymbal/README.md)

**发声结构**　手带 · 双片对击 · 多点反弹

- **声学求解**　`plateset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　前片倾角 `front_tilt_rad` · 后片倾角 `rear_tilt_rad` · [全部 10 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/clash_cymbals/clash_cymbals.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id clash_cymbals --dest packs/clash_cymbals
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/clash_cymbals/instruments/clash_cymbals/clash_cymbals.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play clash_cymbals --output runs/clash_cymbals
```

加载后根节点为 `/Instrument`。试奏生成 `runs/clash_cymbals/clash_cymbals-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　主峰仍约 316 Hz，包络距离略升高。
