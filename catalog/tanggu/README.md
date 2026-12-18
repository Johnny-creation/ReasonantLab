# 堂鼓 · Tanggu

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="堂鼓 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="堂鼓 · 侧面"></a>
</p>

[← 通鼓](../tom_tom/README.md)　·　[非洲手鼓 →](../djembe/README.md)

**发声结构**　木槌 · 皮膜 · 鼓钉与鼓腹

- **声学求解**　`skinset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左侧落点半径比 `left_radial_fraction` · 右侧落距 `right_drop_m` · [全部 7 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/tanggu/tanggu.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id tanggu --dest packs/tanggu
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/tanggu/instruments/tanggu/tanggu.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play tanggu --output runs/tanggu
```

加载后根节点为 `/Instrument`。试奏生成 `runs/tanggu/tanggu-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　谱峰仍约低 12 Hz，鼓皮厚度和张力不可由单段音频唯一辨识。
