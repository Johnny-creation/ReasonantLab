# 大键琴 · Harpsichord

[← 键盘与自由簧](../families/keys.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="大键琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="大键琴 · 侧面"></a>
</p>

[← 击弦古钢琴](../clavichord/README.md)　·　[管风琴 →](../pipe_organ/README.md)

**发声结构**　顶杆 · 弹性拨子 · 弦列与音板

- **声学求解**　`earlykeys` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　第一键行程 `key_01_m` · 末键行程 `key_51_m` · [全部 51 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/harpsichord/harpsichord.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id harpsichord --dest packs/harpsichord
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/harpsichord/instruments/harpsichord/harpsichord.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play harpsichord --output runs/harpsichord
```

加载后根节点为 `/Instrument`。试奏生成 `runs/harpsichord/harpsichord-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　拨片厚度和外伸量仍需用回键再拨核对。
