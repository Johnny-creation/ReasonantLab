# 古典吉他琴桥机械导纳校准

> 研究记录。下文数字和附件对应该项原始实验。复现整项研究还需要原始测量及当时的开发环境。当前包的运行入口见[项目首页](../README.md)。

**结果。** 用 2018 年测得的 12 条西班牙古典吉他记录估计一组共同参数，在 2019 年测得的 5 把琴上独立检验。60–1000 Hz 内，琴桥驱动点导纳的平均绝对幅值误差由 9.80 降至 5.38 dB。五把琴在驱动点、中央敲击、跨侧传递三项上的幅值误差分别都降低。1002–1800 Hz 的跨侧相位误差从 63.7° 增至 94.8°。当前证据支持该带宽内的幅值改善，尚不能确认木材本构参数、完整辐射场或听感真实性。

![古典吉他留出琴的实测导纳、原模型、估计模型与逐琴误差](../reports/bridgefit/comparison.svg)

## 调用与试听

```python
from resonantlab import library as lib

kind = "classical_guitar"
instrument = lib.create(kind, profile="pooled")
knots = lib.example(kind, 1.2)
block = instrument.advance(knots)
audio = block["audio"]          # 48 kHz 浮点声压代理
bridge = block["vibration"]     # 2400 Hz、6 个琴桥端口位移，m
forces = block["reaction"]      # 手部接触反力，N
```

不提供 profile 时保持库内的原始古典吉他。可指定 `baseline`、`pooled`，或指定 `g01` 到 `g65` 中除 `g07` 和 `g30` 之外的一个编号。每个编号版使用该记录自身的两侧敲击做个别估计。评估整琴留出必须使用 `pooled`，不能用被检验琴自己的编号版。独立接口 `resonantlab.bridgefit.create()` 默认选取 `pooled`。

同一组 1.2 秒手部轨迹和相同数字增益的输出可直接对比 [原模型](../reports/bridgefit/baseline.wav)、[共同参数](../reports/bridgefit/pooled.wav)、[g34 个别参数](../reports/bridgefit/g34.wav)、[g46 个别参数](../reports/bridgefit/g46.wav)。[play.npz](../reports/bridgefit/play.npz) 保存控制、琴桥位移、琴体能量和接触力。以上 WAV 都是求解器计算结果，未调用实测音频、卷积或录音回放。

## 数据来源与许可

实测来自 Robert Mores 于 2021 年公开的 [Zenodo 4604577 档案](https://zenodo.org/records/4604577)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。保留作者、原始标题、DOI、授权地址、六个源文件的 SHA-256 和修改说明，见 [source.json](../reports/bridgefit/source.json)。变换包括选通道、换算 SI、加窗、计算复数导纳、频率抽取、机械参数估计和绘图。原始文件仅存于项目本地的 `.work/bridgefit/`。

[Ducceschi、Russo 和 Webb 的 DAFx 2026 论文](https://www.dafx.de/paper-archive/details/KZ0Ws85vmVK5-Tceo9RZ1w)讨论了从同一档案提取琴桥与辐射模态、联立非线性琴弦的路线。[作者的配套仓库](https://github.com/Nemus-Project/65_modelled_guitars)公开了九组样音和片段，根目录未见独立许可文件。本实验没有使用其中的录音或代码。本文实现沿用 ResonantLab 的有限体积弦与 175 自由度琴体，对既有力学系数做直接辨识。未复现该论文的全部参数提取与 SAV 算法。

[档案测量说明](https://zenodo.org/records/4604577/files/Method.pdf?download=1)中，敲击在低音两弦之间、中间两弦之间和高音两弦之间进行。两支加速度计置于琴桥两侧，各重约 1 g。琴身由琴颈和尾块两点支承，背板自由。传感器的精确偏移未知，此处用最外两对弦在下弦枕上的平均投影代表两侧测点。锤击和加速度的测点仅近似共址。后文“驱动点”采用档案中同侧敲击与测量的定义。实测还包含近场麦克风，当前机械校准没有使用麦克风通道。

### 档案清理与留出

- 原始 MATLAB 矩阵形状为 65 × 144000 × 6。每个编号依次对应低音侧、中央、高音侧三个 1 秒片段，采样率 48 kHz。g07 和 g30 全为缺失值。其余 63 条均通过有限性、幅度范围和输入谱检查，共有 189 个片段。档案给每个测点保留了一次选中敲击。
- 按[原作者的琴型与测量日期表](https://zenodo.org/records/4604577/files/List_of_guitars_description.pdf?download=1)，17 条有效记录标有 classical Spanish。2018 年开发组为 g05、g06、g08、g09、g10、g27、g31、g32、g33、g34、g35、g36。2019 年留出组为 g46、g48、g49、g50、g63。
- 其余 46 条包含弗拉门戈、浪漫时期等琴型。g20 和 g40 是同一把琴在不同场地的测量，两者 60–1000 Hz 驱动点幅值平均差为 2.31 dB。这一对只作重复性参考。63 表示有效编号总数，不能解释成 63 把不同的古典吉他。[逐条检查](../reports/bridgefit/records.csv)列出各敲击峰值与分组。
- 对所有 63 条记录另做编号版参数辨识，这部分不改变共同参数。跨琴型套用相同尼龙吉他几何只能得到等效机械近似，不能复原各编号的实际形制、配弦、调弦、损伤或音孔状态。

### 导纳换算

按[作者提供的标定常数](https://zenodo.org/records/4604577/files/batch_extract_bridge_mobility_archive.m?download=1)，归一化满量程为 10000 mV，锤灵敏度 92.90 mV/lbf，加速度灵敏度 10.64 mV/g。力乘 10000 × 4.4482 / 92.90，加速度乘 10000 × 9.80665 / 10.64。各片段从首样本起乘以原档案使用的余弦衰减窗。每个锤击位和传感器的导纳取 Y(f) = A(f) / [i 2π f F(f)]，量纲为 m/(N·s)。A、F 分别为加窗加速度与力的 FFT。

原 MATLAB 图用一阶前向差分求锤信号导数，仅取幅度。这里用频域导数保留相位，免去半采样偏移。对全部有效编号逐频核对，两种幅度计算的最大差值为 0.281 dB 以内。1 秒 FFT 本身的频率间距为 1 Hz。[mobility.npz](../reports/bridgefit/mobility.npz) 保存 60–1800 Hz、2 Hz 间隔的复数导纳，数组顺序为记录、频率、低音或高音传感器、低音或中央或高音锤击。该表只用于离线拟合和复核。

## 在现有琴体上辨识参数

[bridgefit.c](../resonantlab/bridgefit.c) 读取原生 [spatial_body.h](../resonantlab/spatial_body.h) 的质量 M、对角弯曲刚度 K₀、黏性阻尼 C、腔内空气压缩和八处边缘接合弹簧 G。完整刚度 K = K₀ + GGᵀ。矩阵有 100 个面板、42 个背板、32 个侧板和 1 个音孔空气自由度。令 L 为琴桥三处载荷投影，P 为其最外两列。在估计和测点评估时，将两个 1 g 传感器作为附加集中质量，取 Mₘ = M + 0.001 PPᵀ。演奏时移去传感器质量。

步长 h 为 1/96000 秒。对原生交错速度更新的频率响应，取 Ω = 2 sin(πfh)/h，s = i sin(2πfh)/h。两侧测点与三处锤击的 2 × 3 复导纳为

```text
Y = s Pᵀ (K − Ω² Mₘ + s C)⁻¹ L
```

[bridgefit.py](../resonantlab/bridgefit.py) 通过 Woodbury 公式仅求解九个耦合弹簧及两个传感器质量对应的小系统。对每个系数，复对称系统的灵敏度通过载荷解与矩阵导数的双线性型计算。直接积分原生琴体和闭式频响的对照不带传感器，三处分别施加单步 1 N 力脉冲。1 秒后的频域比对最大绝对误差低于 3 × 10⁻¹⁵ m/(N·s)，自由衰减无可测能量增长。

[训练程序](../tools/bridgefit_train.py)只拟合低音和高音两个同侧驱动通道。60–300 Hz 取 2 Hz 间隔，304–1000 Hz 取 4 Hz 间隔。共同参数的目标为每频点跨开发琴的 dB 均值和复相位单位向量的均值。幅值残差与相位向量残差分量乘 (f/200)⁻⁰·²⁸，相位残差另乘 4。对数参数以原模型为中心加入正则项，使用带边界的 soft-L1 最小二乘。固定种子的 256 个 Sobol 候选先按 10 Hz 粗网格筛选，前五个候选与全一基线分别优化，再按开发损失选取。个别参数以冻结后的共同参数为初始值，使用当前记录自己的两个驱动通道。

| 等效参数 | 搜索倍率 | 共同倍率 |
|---|---|---|
| 面板面密度 | 0.65–2.10 | 0.650 |
| 面板纵向弯曲项 | 0.35–3.00 | 3.000 |
| 面板混合弯曲项 | 0.35–3.00 | 2.072 |
| 面板横向弯曲项 | 0.35–3.00 | 0.358 |
| 面板黏性阻尼 | 0.35–6.00 | 6.000 |
| 背板弯曲刚度 | 0.50–1.70 | 1.700 |
| 背板黏性阻尼 | 0.40–5.00 | 5.000 |
| 腔体压缩刚度 | 0.67–1.60 | 0.670 |
| 音孔空气等效质量 | 0.67–1.60 | 0.670 |
| 边缘接合弹簧 | 0.25–4.00 | 4.000 |

**可辨识性限制。** 共同参数有八项到达预设边界。共同谱平均、固定箱形、模态截断和缺少真实音梁分布都可能由等效阻尼或刚度吸收。低音侧与高音侧在该对称模型中互为镜像。实物的非对称音梁、精确测点偏差、弦负载和支承条件未能单独辨识。[系数文件](../resonantlab/bridgefit.json)保存十项正倍率。全部参数组的质量和阻尼为正，完整刚度正定，壳体最大 hω 为 1.278 以内。该界只针对孤立线性壳体。原虚拟麦克风权重仍沿用已有模型。

## 结果与复现

下表为 2019 年五把整琴留出结果。每把琴先对频率和对应的两个传递通道取均值，再对琴等权平均。幅值使用 dB 绝对误差，相位使用主值角差的绝对值。后两种传递通道从未进入拟合，1002–1800 Hz 整段也从未进入拟合。

| 频段 Hz | 测量路径 | 幅值 dB，原模型 → 共同参数 | 相位 °，原模型 → 共同参数 |
|---|---|---|---|
| 60–1000 | 同侧驱动 | 9.80 → 5.38 | 65.2 → 39.1 |
| 60–1000 | 中央敲击 | 10.27 → 5.53 | 69.5 → 41.0 |
| 60–1000 | 跨侧传递 | 10.55 → 8.52 | 80.8 → 58.8 |
| 1002–1800 | 同侧驱动 | 6.05 → 4.63 | 40.9 → 41.6 |
| 1002–1800 | 中央敲击 | 7.19 → 4.24 | 51.9 → 53.8 |
| 1002–1800 | 跨侧传递 | 7.93 → 6.81 | 63.7 → 94.8 |

完整结果见 [分组表](../reports/bridgefit/summary.csv)、[逐琴表](../reports/bridgefit/per_guitar.csv)、[稳定性与边界项](../reports/bridgefit/stability.csv) 和 [正向验证](../reports/bridgefit/checks.json)。演奏时只在重置后修改原生琴体的质量、刚度和阻尼，原有弦与琴桥继续双向联算。相同控制下，共同参数相对原模型的琴桥位移和手部反力时序 L² 相对差约为 68% 和 10%。这些变化证明参数进入了动力学闭环。两者空动作均静默，分块与整段输出一致。非线性接触会放大浮点误差，跨平台比较宜复核传递函数和统计指标。

在项目根目录可直接复核现有的派生数据、系数和原生正向求解器。

```bash
.venv/bin/python -B -m pytest -q tests/test_bridgefit.py
.venv/bin/python -B -m tools.bridgefit_audit
.venv/bin/python -B -m tools.bridgefit_figure
```

从公开原始测量重新生成全部结果时，按下列顺序运行。第一步只下载六个指定文件并核对哈希。已有缓存时可省略 `--download`。后续步骤不访问网络。

```bash
.venv/bin/python -B -m tools.bridgefit_source --download
.venv/bin/python -B -m tools.bridgefit_train
.venv/bin/python -B -m tools.bridgefit_audit
.venv/bin/python -B -m tools.bridgefit_figure
.venv/bin/python -B -m pytest -q tests/test_bridgefit.py
```
