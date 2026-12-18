# 钢弦木吉他 · Steel-string guitar

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="钢弦木吉他 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="钢弦木吉他 · 侧面"></a>
<br>
<a href="detail-2.png"><img src="detail-2.png" width="48%" alt="钢弦木吉他 · 局部特写 1"></a>
<a href="detail-3.png"><img src="detail-3.png" width="48%" alt="钢弦木吉他 · 局部特写 2"></a>
</p>

[← 古典吉他](../classical_guitar/README.md)　·　[电吉他 →](../electric_guitar/README.md)

**发声结构**　钢弦 · 琴桥 · 面板

- **声学求解**　`continuum` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`，另传滚转角
- **内部通道**　触头半径 `tool_0_radius_mm` · 摩擦系数 `tool_0_friction` · [全部 150 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/steel_guitar/steel_guitar.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id steel_guitar --dest packs/steel_guitar
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/steel_guitar/instruments/steel_guitar/steel_guitar.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play steel_guitar --output runs/steel_guitar
```

加载后根节点为 `/Instrument`。试奏生成 `runs/steel_guitar/steel_guitar-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　拨片与琴弦的倾角和速度未在同一把琴上独立测量。
