# 竖笛 · Recorder

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="竖笛 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="竖笛 · 侧面"></a>
</p>

[← 短笛](../piccolo/README.md)　·　[竹笛 →](../dizi/README.md)

**发声结构**　风道 · 斜刃 · 八个指孔

- **声学求解**　`fipple` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `breath_pa` · 拇指孔开度 `thumb_open` · [全部 11 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/recorder/recorder.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id recorder --dest packs/recorder
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/recorder/instruments/recorder/recorder.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play recorder --output runs/recorder
```

加载后根节点为 `/Instrument`。试奏生成 `runs/recorder/recorder-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　现代竖笛与馆藏制式不同。两个重叠音频带距离下降，但馆藏八指法一项超出25音分。
