# 古筝 · Guzheng

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="古筝 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="古筝 · 侧面"></a>
</p>

[← 古琴](../guqin/README.md)　·　[扬琴 →](../yangqin/README.md)

**发声结构**　指甲 · 双弦段 · 活动筝码 · 桐木面板

- **声学求解**　`zither` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左手压力 `left_force_N` · 推弦力 `push_N` · [全部 9 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/guzheng/guzheng.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id guzheng --dest packs/guzheng
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/guzheng/instruments/guzheng/guzheng.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play guzheng --output runs/guzheng
```

加载后根节点为 `/Instrument`。试奏生成 `runs/guzheng/guzheng-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　各琴码左右弦段的摩擦滑移与按弦力尚缺实测。
