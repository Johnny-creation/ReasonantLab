# 口琴 · Harmonica

[← 键盘与自由簧](../families/keys.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="口琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="口琴 · 侧面"></a>
</p>

[← 手风琴](../accordion/README.md)　·　[口风琴 →](../melodica/README.md)

**发声结构**　十孔 · 吹吸双簧 · 共用口腔

- **声学求解**　`pallet` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 第一孔 `mouth_1` · [全部 12 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/harmonica/harmonica.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id harmonica --dest packs/harmonica
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/harmonica/instruments/harmonica/harmonica.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play harmonica --output runs/harmonica
```

加载后根节点为 `/Instrument`。试奏生成 `runs/harmonica/harmonica-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　等效口腔容积独立扫描。补充实录缺力度，稳定近邻减少一份。
