# 大号 · Tuba

[← 铜管](../families/brass.md)　[项目首页](../../README.md)　[单件规格](asset.json)

<p align="center">
<a href="front.png"><img src="front.png" width="48%" alt="大号 · 正面"></a>
<a href="side.png"><img src="side.png" width="48%" alt="大号 · 侧面"></a>
</p>

[← 长号](../trombone/README.md)　·　[定音鼓 →](../timpani/README.md)

**发声结构**　大号 · 三组活塞 · 回弯扩张管

- **声学求解**　`lowbrass` · `Voice` · 控制 2,400 Hz · 音频 48,000 Hz
- **驱动输入**　供气与演奏控制 `N × 通道数`，首列为气压
- **内部通道**　唇张力比 `lip_tension_ratio` · 第一活塞行程 `piston_1_mm` · [全部 6 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `instruments/tuba/tuba.usdz`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id tuba --dest packs/tuba
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/tuba/instruments/tuba/tuba.usdz")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play tuba --output runs/tuba
```

加载后根节点为 `/Instrument`。试奏生成 `runs/tuba/tuba-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　压力扫查有新增拒判。原始声压非零，不能直接当作无声。
