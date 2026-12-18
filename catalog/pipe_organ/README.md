# 管风琴 · Pipe organ

[← 键盘与自由簧](../families/keys.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="管风琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="管风琴 · 侧面"></a>
</p>

[← 大键琴](../harpsichord/README.md)　·　[手风琴 →](../accordion/README.md)

**发声结构**　共享风室 · 键阀 · 13 支木质闭管

- **声学求解**　`fipple` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　风箱压力 `bellows_pa` · 第一键行程 `key_01_m` · [全部 15 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/pipe_organ/pipe_organ.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id pipe_organ --dest packs/pipe_organ
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/pipe_organ/instruments/pipe_organ/pipe_organ.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play pipe_organ --output runs/pipe_organ
```

加载后根节点为 `/Instrument`。试奏生成 `runs/pipe_organ/pipe_organ-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　仅一档音栓，无额外录音交叉验证。
