# 萨克斯管 · Alto saxophone

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="萨克斯管 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="萨克斯管 · 侧面"></a>
</p>

[← 单簧管](../clarinet/README.md)　·　[双簧管 →](../oboe/README.md)

**发声结构**　中音萨克斯 · 单簧 · 折返锥管

- **声学求解**　`reedwinds` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 唇力 `lip_force_n` · [全部 25 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/saxophone/saxophone.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id saxophone --dest packs/saxophone
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/saxophone/instruments/saxophone/saxophone.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play saxophone --output runs/saxophone
```

加载后根节点为 `/Instrument`。试奏生成 `runs/saxophone/saxophone-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　八度键开度单独扫查，补充文件的稳定同音数减少。
