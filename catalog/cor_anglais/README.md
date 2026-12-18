# 英国管 · English horn

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="英国管 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="英国管 · 侧面"></a>
</p>

[← 双簧管](../oboe/README.md)　·　[巴松管 →](../bassoon/README.md)

**发声结构**　英国管 · 弯接管 · 梨形口

- **声学求解**　`reedwinds` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 唇力 `lip_force_n` · [全部 23 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/cor_anglais/cor_anglais.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id cor_anglais --dest packs/cor_anglais
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/cor_anglais/instruments/cor_anglais/cor_anglais.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play cor_anglais --output runs/cor_anglais
```

加载后根节点为 `/Instrument`。试奏生成 `runs/cor_anglais/cor_anglais-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　六条同档文件均保持稳定同音，音差中位数从11.1增至14.7音分。调整还需独立验证。
