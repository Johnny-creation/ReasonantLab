# 笙 · Sheng

[← 气鸣](../families/winds.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="笙 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="笙 · 侧面"></a>
</p>

[← 葫芦丝](../hulusi/README.md)　·　[单簧管 →](../clarinet/README.md)

**发声结构**　自由簧 · 共用气室 · 十七根音管

- **声学求解**　`sheng` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　气压 `pressure_pa` · 第一管遮孔 `cover_1` · [全部 19 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/sheng/sheng.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id sheng --dest packs/sheng
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/sheng/instruments/sheng/sheng.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play sheng --output runs/sheng
```

加载后根节点为 `/Instrument`。试奏生成 `runs/sheng/sheng-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　主窗实录无管序，二次谐波占优。第7管另列三个窗口，未匹配吹压。
