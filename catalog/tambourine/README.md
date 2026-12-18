# 铃鼓 · Tambourine

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="铃鼓 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="铃鼓 · 侧面"></a>
</p>

[← 卡洪鼓](../cajon/README.md)　·　[沙锤 →](../maracas/README.md)

**发声结构**　手腕 · 皮膜与木框 · 双排铃片

- **声学求解**　`skinset` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　击打位移 `tap_m` · 握持位移 `frame_grip_m` · [全部 4 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/tambourine/tambourine.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id tambourine --dest packs/tambourine
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/tambourine/instruments/tambourine/tambourine.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play tambourine --output runs/tambourine
```

加载后根节点为 `/Instrument`。试奏生成 `runs/tambourine/tambourine-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　拍击和摇动应分开，铃片高频不足。
