# 板胡 · Banhu

[← 拉弦](../families/bowed.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="板胡 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="板胡 · 侧面"></a>
</p>

[← 高胡](../gaohu/README.md)　·　[古典吉他 →](../classical_guitar/README.md)

**发声结构**　椰壳共鸣腔 · 桐木振板

- **声学求解**　`strings7` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　弓速 `bow_speed_m_s` · 按弦力 `finger_load_N` · [全部 7 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/banhu/banhu.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id banhu --dest packs/banhu
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/banhu/instruments/banhu/banhu.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play banhu --output runs/banhu
```

加载后根节点为 `/Instrument`。试奏生成 `runs/banhu/banhu-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　木板横向弯曲刚度仍为等效估计，需用扫频测量验证板厚与木纹。没有独立实录文件。
