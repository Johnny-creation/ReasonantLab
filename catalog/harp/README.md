# 竖琴 · Harp

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="竖琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="竖琴 · 侧面"></a>
<br>
<a href="detail-2.png"><img src="detail-2.png" width="48%" alt="竖琴 · 局部特写 1"></a>
<a href="detail-3.png"><img src="detail-3.png" width="48%" alt="竖琴 · 局部特写 2"></a>
</p>

[← 扬琴](../yangqin/README.md)　·　[三角钢琴 →](../grand_piano/README.md)

**发声结构**　圆头拨指 · 34 弦 · 弦眼与渐薄音板 · 共鸣箱

- **声学求解**　`strings7` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　拨指半径 `pick_radius_m` · 制音力 `mute_N` · [全部 5 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/harp/harp.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id harp --dest packs/harp
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/harp/instruments/harp/harp.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play harp --output runs/harp
```

加载后根节点为 `/Instrument`。试奏生成 `runs/harp/harp-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　34 弦共用音板模型，端部口辐射与琴颈支承未单独校准。
