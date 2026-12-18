# 葫芦丝 · Hulusi

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="葫芦丝 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="葫芦丝 · 侧面"></a>
</p>

[← 陶笛](../ocarina/README.md)　·　[笙 →](../sheng/README.md)

**发声结构**　葫芦丝 · 七指孔 · 两支副管

- **声学求解**　`gourd` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 左副管开度 `left_drone_open` · [全部 11 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/hulusi/hulusi.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id hulusi --dest packs/hulusi
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/hulusi/instruments/hulusi/hulusi.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play hulusi --output runs/hulusi
```

加载后根节点为 `/Instrument`。试奏生成 `runs/hulusi/hulusi-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　主窗实录调别不符。重叠音区11窗均在25音分内，圆角补充拟合在弱奏退步。
