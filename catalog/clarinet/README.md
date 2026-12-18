# 单簧管 · Clarinet

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="单簧管 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="单簧管 · 侧面"></a>
</p>

[← 笙](../sheng/README.md)　·　[萨克斯管 →](../saxophone/README.md)

**发声结构**　单簧片 · 圆柱管 · 音孔

- **声学求解**　`reeds` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 唇力 `lip_force_n` · [全部 27 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/clarinet/clarinet.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id clarinet --dest packs/clarinet
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/clarinet/instruments/clarinet/clarinet.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play clarinet --output runs/clarinet
```

加载后根节点为 `/Instrument`。试奏生成 `runs/clarinet/clarinet-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　改变簧片弹性、唇力和泛音键。补充样本频带距离微升。
