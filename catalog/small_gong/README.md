# 小锣 · Small gong

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="小锣 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="小锣 · 侧面"></a>
</p>

[← 大锣](../gong/README.md)　·　[三角铁 →](../triangle/README.md)

**发声结构**　手持铜锣 · 浅拱面 · 周缘约束

- **声学求解**　`plateset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　落点半径比 `radial_fraction` · 方位角 `azimuth_rad` · [全部 10 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/small_gong/small_gong.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id small_gong --dest packs/small_gong
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/small_gong/instruments/small_gong/small_gong.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play small_gong --output runs/small_gong
```

加载后根节点为 `/Instrument`。试奏生成 `runs/small_gong/small_gong-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　锣心厚度梯度未量测，主峰偏低。
