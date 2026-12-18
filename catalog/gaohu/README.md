# 高胡 · Gaohu

[← 拉弦](../families/bowed.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="高胡 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="高胡 · 侧面"></a>
</p>

[← 中胡](../zhonghu/README.md)　·　[板胡 →](../banhu/README.md)

**发声结构**　圆形琴筒 · 双弦与张膜

- **声学求解**　`strings7` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　弓速 `bow_speed_m_s` · 按弦力 `finger_load_N` · [全部 7 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/gaohu/gaohu.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id gaohu --dest packs/gaohu
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/gaohu/instruments/gaohu/gaohu.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play gaohu --output runs/gaohu
```

加载后根节点为 `/Instrument`。试奏生成 `runs/gaohu/gaohu-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　参考琴六角筒，模型圆筒。实录相对标准定弦有偏移，不能等同于同琴测量。
