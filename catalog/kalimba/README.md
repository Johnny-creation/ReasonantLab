# 卡林巴琴 · Kalimba

[← 条板与钟](../families/bars.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="卡林巴琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="卡林巴琴 · 侧面"></a>
</p>

[← 编钟](../bianzhong/README.md)　·　[小提琴 →](../violin/README.md)

**发声结构**　指端压弯 · 双支点簧舌 · 箱板与音孔

- **声学求解**　`chimes` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　相对位置 `span_fraction` · 握持位移 `grip_travel_m` · [全部 4 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/kalimba/kalimba.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id kalimba --dest packs/kalimba
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/kalimba/instruments/kalimba/kalimba.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play kalimba --output runs/kalimba
```

加载后根节点为 `/Instrument`。试奏生成 `runs/kalimba/kalimba-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　实录为同名 A4 的有损预览，未核同琴。
