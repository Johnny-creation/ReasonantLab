# 大锣 · Large gong

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="大锣 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="大锣 · 侧面"></a>
</p>

[← 吊镲](../suspended_cymbal/README.md)　·　[小锣 →](../small_gong/README.md)

**发声结构**　锣槌 · 平面锣心 · 锥形锣肩

- **声学求解**　`drums` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左槌落距 `left_drop_m` · 制音 `mute` · [全部 8 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/gong/gong.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id gong --dest packs/gong
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/gong/instruments/gong/gong.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play gong --output runs/gong
```

加载后根节点为 `/Instrument`。试奏生成 `runs/gong/gong-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　锣径和转肩轮廓不详，主峰偏高。
