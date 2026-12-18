# 口风琴 · Melodica

[← 键盘与自由簧](../families/keys.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="口风琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="口风琴 · 侧面"></a>
</p>

[← 口琴](../harmonica/README.md)　·　[长笛 →](../flute/README.md)

**发声结构**　吹管 · 25 个琴键与气阀 · 黄铜簧

- **声学求解**　`pallet` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 首个气阀 `valve_1` · [全部 27 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/melodica/melodica.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id melodica --dest packs/melodica
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/melodica/instruments/melodica/melodica.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play melodica --output runs/melodica
```

加载后根节点为 `/Instrument`。试奏生成 `runs/melodica/melodica-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　主窗单音可用。补充同乐器文件不足，暂不能判断多音泛化。
