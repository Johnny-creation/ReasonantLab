# 中胡 · Zhonghu

[← 拉弦](../families/bowed.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="中胡 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="中胡 · 侧面"></a>
</p>

[← 二胡](../erhu/README.md)　·　[高胡 →](../gaohu/README.md)

**发声结构**　八方琴筒 · 低音弦组与张膜

- **声学求解**　`strings7` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　弓速 `bow_speed_m_s` · 按弦力 `finger_load_N` · [全部 7 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/zhonghu/zhonghu.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id zhonghu --dest packs/zhonghu
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/zhonghu/instruments/zhonghu/zhonghu.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play zhonghu --output runs/zhonghu
```

加载后根节点为 `/Instrument`。试奏生成 `runs/zhonghu/zhonghu-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　较高分音偏差仍大，膜面各向异性和琴码质量需独立测量。
