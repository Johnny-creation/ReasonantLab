# 马林巴琴 · Marimba

[← 条板与钟](../families/bars.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="马林巴琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="马林巴琴 · 侧面"></a>
</p>

[← 木鱼](../muyu/README.md)　·　[木琴 →](../xylophone/README.md)

**发声结构**　双槌 · 削切音条 · 共鸣管

- **声学求解**　`mallets` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左槌落距 `left_drop_m` · 右槌落距 `right_drop_m` · [全部 6 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/marimba/marimba.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id marimba --dest packs/marimba
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/marimba/instruments/marimba/marimba.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play marimba --output runs/marimba
```

加载后根节点为 `/Instrument`。试奏生成 `runs/marimba/marimba-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　同型号异槌条件仅作外部对照，拟合改善很小。
