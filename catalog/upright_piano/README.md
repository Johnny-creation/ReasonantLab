# 立式钢琴 · Upright piano

[← 键盘与自由簧](../families/keys.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="立式钢琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="立式钢琴 · 侧面"></a>
</p>

[← 三角钢琴](../grand_piano/README.md)　·　[击弦古钢琴 →](../clavichord/README.md)

**发声结构**　立式击弦机 · 回位弹簧 · 交叉弦列 · 竖直音板

- **声学求解**　`upright` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　第一键行程 `key_01_m` · 延音踏板 `sustain` · [全部 91 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/upright_piano/upright_piano.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id upright_piano --dest packs/upright_piano
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/upright_piano/instruments/upright_piano/upright_piano.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play upright_piano --output runs/upright_piano
```

加载后根节点为 `/Instrument`。试奏生成 `runs/upright_piano/upright_piano-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　槌毡压缩与触键速度尚未分离，多力度数据不足。
