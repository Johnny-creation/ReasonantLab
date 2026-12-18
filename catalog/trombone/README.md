# 长号 · Trombone

[← 铜管](../families/brass.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="长号 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="长号 · 侧面"></a>
</p>

[← 圆号](../horn/README.md)　·　[大号 →](../tuba/README.md)

**发声结构**　双唇 · 号嘴 · 双程滑管

- **声学求解**　`brass` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　唇张力比 `lip_tension_ratio` · 滑管位移 `slide_mm` · [全部 5 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/trombone/trombone.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id trombone --dest packs/trombone
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/trombone/instruments/trombone/trombone.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play trombone --output runs/trombone
```

加载后根节点为 `/Instrument`。试奏生成 `runs/trombone/trombone-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　185 mm定管与连续滑动分测。降三半音后仍有超过60音分偏差。
