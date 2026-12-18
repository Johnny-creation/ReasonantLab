# 竹笛 · Dizi

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="竹笛 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="竹笛 · 侧面"></a>
</p>

[← 竖笛](../recorder/README.md)　·　[洞箫 →](../xiao/README.md)

**发声结构**　射流 · 音孔 · 笛膜

- **声学求解**　`flutes` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 射流角度 `angle_deg` · [全部 10 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/dizi/dizi.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id dizi --dest packs/dizi
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/dizi/instruments/dizi/dizi.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play dizi --output runs/dizi
```

加载后根节点为 `/Instrument`。试奏生成 `runs/dizi/dizi-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　F调梆笛模型对A调曲笛录音，不能视为同制式。膜孔封堵与材料黏弹性需补测。
