# 中阮 · Zhongruan

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="中阮 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="中阮 · 侧面"></a>
</p>

[← 琵琶](../pipa/README.md)　·　[古琴 →](../guqin/README.md)

**发声结构**　四弦 · 高品 · 圆形音箱

- **声学求解**　`courses` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　拨点横坐标 `pick_x_m` · 制音量 `damping` · [全部 11 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/zhongruan/zhongruan.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id zhongruan --dest packs/zhongruan
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/zhongruan/instruments/zhongruan/zhongruan.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play zhongruan --output runs/zhongruan
```

加载后根节点为 `/Instrument`。试奏生成 `runs/zhongruan/zhongruan-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　缺持琴边界下的面板振型和各品位扫频。
