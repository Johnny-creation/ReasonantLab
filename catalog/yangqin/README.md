# 扬琴 · Yangqin

[← 拨弦与击弦](../families/plucked.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="扬琴 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="扬琴 · 侧面"></a>
</p>

[← 古筝](../guzheng/README.md)　·　[竖琴 →](../harp/README.md)

**发声结构**　双琴竹 · 跨码复弦 · 五排琴码

- **声学求解**　`yangqin` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　左竹硬度 `left_hardness` · 右竹硬度 `right_hardness` · [全部 9 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/yangqin/yangqin.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id yangqin --dest packs/yangqin
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/yangqin/instruments/yangqin/yangqin.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play yangqin --output runs/yangqin
```

加载后根节点为 `/Instrument`。试奏生成 `runs/yangqin/yangqin-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　实录音高低于标准 C4，另测同录音预张力。琴竹的实际刚度、左右击弦位置未核实。
