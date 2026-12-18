# 沙锤 · Maracas

[← 鼓与打击](../families/percussion.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="沙锤 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="沙锤 · 侧面"></a>
</p>

[← 铃鼓](../tambourine/README.md)　·　[踩镲 →](../hi_hat/README.md)

**发声结构**　手柄 · 37 颗粒 · 球壳

- **声学求解**　`mallets` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　双工具轨迹，乐器局部坐标（米）`N × 2 × 3`
- **内部通道**　手柄水平位移 `grip_dx_m` · 手柄竖直位移 `grip_dz_m` · [全部 3 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/maracas/maracas.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id maracas --dest packs/maracas
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/maracas/instruments/maracas/maracas.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play maracas --output runs/maracas
```

加载后根节点为 `/Instrument`。试奏生成 `runs/maracas/maracas-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　补充样本为异型沙锤，填充量未匹配。
