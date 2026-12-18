# 钟琴 · Glockenspiel

[← 条板与钟](../families/bars.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="钟琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="钟琴 · 侧面"></a>
</p>

[← 颤音琴](../vibraphone/README.md)　·　[管钟 →](../tubular_bell/README.md)

**发声结构**　钢音条 · 弹性柱座 · 共鸣管

- **声学求解**　`barsbank` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左槌横坐标 `left_x_m` · 右槌落距 `right_drop_m` · [全部 10 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/glockenspiel/glockenspiel.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id glockenspiel --dest packs/glockenspiel
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/glockenspiel/instruments/glockenspiel/glockenspiel.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play glockenspiel --output runs/glockenspiel
```

加载后根节点为 `/Instrument`。试奏生成 `runs/glockenspiel/glockenspiel-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　4 kHz 附近实录分音不能由槌头优化替代。
