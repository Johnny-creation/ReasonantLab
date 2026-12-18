# 低音大鼓 · Bass drum

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="低音大鼓 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="低音大鼓 · 侧面"></a>
</p>

[← 定音鼓](../timpani/README.md)　·　[小军鼓 →](../snare/README.md)

**发声结构**　踏板 · 摆槌 · 双膜鼓腔

- **声学求解**　`skinset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　槌头高度比 `beater_height_fraction` · 踏板行程 `pedal_arc_m` · [全部 3 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/bass_drum/bass_drum.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id bass_drum --dest packs/bass_drum
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/bass_drum/instruments/bass_drum/bass_drum.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play bass_drum --output runs/bass_drum
```

加载后根节点为 `/Instrument`。试奏生成 `runs/bass_drum/bass_drum-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　实录为鼓槌，踏板击打与该激励不同。
