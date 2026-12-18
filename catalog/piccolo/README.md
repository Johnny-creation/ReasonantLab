# 短笛 · Piccolo

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="短笛 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="短笛 · 侧面"></a>
</p>

[← 长笛](../flute/README.md)　·　[竖笛 →](../recorder/README.md)

**发声结构**　横吹 · 逆锥管 · 十六键

- **声学求解**　`jetpipes` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `breath_Pa` · 射流角度 `jet_angle_deg` · [全部 20 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/piccolo/piccolo.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id piccolo --dest packs/piccolo
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/piccolo/instruments/piccolo/piccolo.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play piccolo --output runs/piccolo
```

加载后根节点为 `/Instrument`。试奏生成 `runs/piccolo/piccolo-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　1.75与1.90倍口压之间出现倍频跳变，需区分超吹与估计混淆。另24份文件缺力度。
