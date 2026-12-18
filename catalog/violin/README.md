# 小提琴 · Violin

[← 拉弦](../families/bowed.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="小提琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="小提琴 · 侧面"></a>
<br>
<a href="detail-2.png"><img src="detail-2.png" width="31%" alt="小提琴 · 局部特写 1"></a>
<a href="detail-3.png"><img src="detail-3.png" width="31%" alt="小提琴 · 局部特写 2"></a>
<a href="detail-4.png"><img src="detail-4.png" width="31%" alt="小提琴 · 局部特写 3"></a>
</p>

[← 卡林巴琴](../kalimba/README.md)　·　[中提琴 →](../viola/README.md)

**发声结构**　弓毛 · 弦 · 琴桥 · 琴体

- **声学求解**　`bowed` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`，另传滚转角
- **内部通道**　弓速 `bow_speed_m_s` · 弓力 `bow_force_N` · [全部 17 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/violin/violin.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id violin --dest packs/violin
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/violin/instruments/violin/violin.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play violin --output runs/violin
```

加载后根节点为 `/Instrument`。试奏生成 `runs/violin/violin-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　琴桥高频共振峰和肩托边界还缺同一把琴的导纳测量。
