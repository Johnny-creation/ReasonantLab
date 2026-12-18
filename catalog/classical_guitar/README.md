# 古典吉他 · Classical guitar

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="古典吉他 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="古典吉他 · 侧面"></a>
<br>
<a href="detail-2.png"><img src="detail-2.png" width="48%" alt="古典吉他 · 局部特写 1"></a>
<a href="detail-3.png"><img src="detail-3.png" width="48%" alt="古典吉他 · 局部特写 2"></a>
</p>

[← 板胡](../banhu/README.md)　·　[钢弦木吉他 →](../steel_guitar/README.md)

**发声结构**　尼龙弦 · 扇形音梁 · 共鸣箱

- **声学求解**　`fretted` · `FreeBinding` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　工具轨迹，世界坐标（米）`N × 工具数 × 3`
- **内部通道**　触头半径 `tool_0_radius_mm` · 摩擦系数 `tool_0_friction` · [全部 150 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/classical_guitar/classical_guitar.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id classical_guitar --dest packs/classical_guitar
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/classical_guitar/instruments/classical_guitar/classical_guitar.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play classical_guitar --output runs/classical_guitar
```

加载后根节点为 `/Instrument`。试奏生成 `runs/classical_guitar/classical_guitar-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　固定琴体。弦钮几何为静态，琴头新版仅做局部碰撞复核。单音夹具成绩不代表机器人完成曲目。
