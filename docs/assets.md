# 单件乐器与声学求解

[72 件索引](../catalog/README.md) · [逐件实测](../catalog/validation.csv) · [交互网页](web.md) · [包校验值](../catalog/packs.sha256)

查一件乐器从它的 ID 开始。例如 [violin](../catalog/violin/asset.json) 记录了弓速、弓力、触弦点、网格、碰撞体、参考实录和当前未验证的边界。目录采用 [Gym-Anything Robotics](https://gym-anything.github.io/robotics/) 的单体组织思路，参考了其 [G1 规格文件](https://github.com/gym-anything/robotics/blob/bcf1df833283d13a69da154f45935ce28467faf0/src/robots/models/g1/robot.json)。这里沿用乐器自身的控制接口和 SI 单位。

## 先查目录

从仓库根目录运行。查询、校验文件和解包只需要 Python 标准库。

```bash
python scripts/assets.py list 拉弦
python scripts/assets.py show violin
python scripts/assets.py verify
```

`verify` 不带包路径时只检查仓内索引、单件规格和署名文件。外置包默认放在仓库的同级目录 `ResonantLab-Packs/`，可按用途单独取用。

| 文件 | 大小 | 用途 |
|---|---:|---|
| `instruments-72.zip` | 422.5 MiB | 72 份自包含 USDZ、规格和署名 |
| `studio-72.zip` | 90.0 MiB | 两个匹配的求解器版本和激励轨迹，试奏时还需 USDZ 包 |
| `web-assets.zip` | 291.2 MiB | 网页展厅和双臂工作台使用的派生几何，独立于前两包 |

## 单件打开

```bash
python -m pip install -e '.[assets]'
python scripts/assets.py verify --pack ../ResonantLab-Packs/instruments-72.zip --usd
python scripts/assets.py extract --dest packs/solo --id violin
```

`--id` 可以重复。省略时选择全部。解包目标必须是新目录。程序先核对归档成员、大小、仓内规格与所选 USDZ 的 SHA-256。加 `--usd` 时，每次只在临时目录里放一件，使用 OpenUSD 检查根节点、坐标系、质量单位、播放坐标框、几何、碰撞图元、求解器标识和外部依赖。72 件均通过独立加载。25 件不含带 RigidBodyAPI 的图元，固定边界和碰撞代理仍需配合外部驱动。

```python
from pxr import Usd
stage = Usd.Stage.Open("packs/solo/instruments/violin/violin.usdz")
prim = stage.GetDefaultPrim()
assert str(prim.GetPath()) == "/Instrument"
print(prim.GetAttribute("rl:kind").Get())
print(prim.GetAttribute("rl:controls").Get())
```

在 Isaac Sim 中可将同一文件作为引用放在独立路径下。打开资产仅加载几何与物理描述。下面的声学试验在 CPU 上推进，不启动 Isaac Sim、机器人控制器或音频设备。

## 试奏与撤去激励

需要 NumPy、SciPy、OpenUSD 和可在命令行调用的 C 编译器。求解器包包含可执行源代码，请从可信版本获取。脚本按[仓内清单](../catalog/studio.lock.json)核对全部 443 个文件，再在独立 Python 进程加载匹配的求解器。可用 `--assets` 和 `--runtime` 更换两个包的位置。

```bash
python scripts/studio.py verify
python scripts/studio.py play classical_guitar violin triangle flute --output runs/quartet
```

每件单独模拟，输出目录可以共用，重跑时换一个新目录避免覆盖。先听 `<id>-listen.wav`。它按该次峰值施加一个记录在 JSON 的固定倍率，并转为 16 位 PCM。不同试听文件不能直接比较响度。原始浮点 `<id>.wav` 与 `<id>-idle.wav` 保留求解器原量级，峰值可能大于 1。NPZ 记录动作与对照边界，JSON 记录长度、均方根幅值、峰值和音频哈希。

| 组别 | 件数 | 2,400 Hz 输入边界 | 负对照 |
|---|---:|---|---|
| Guitar | 1 | 半径 3 mm、刚度 1,800 N/m 的球形触头在距桥 110.5 mm 处横越一弦 | 同轨迹抬高 20 mm |
| Strings | 23 | 双工具局部坐标，部分含滚转角 | 双工具回到初始悬停位，滚转归零 |
| Impact | 26 | 双工具局部坐标，包含键盘、风箱和击打机构 | 双工具回到初始悬停位 |
| Air | 22 | 气源与控制通道 | 首列气源归零，保留其他通道 |

控制器从轨迹读位置或供气边界，不读取参考录音。每相邻两帧输出 20 个 48 kHz 采样。单件卡中的 `controls` 描述内部通道，`input_shape` 才是上层驱动的输入。古典吉他 FreeBinding 使用世界坐标，其余工具输入为乐器局部米制坐标。实际复用时，分块输入首帧应与前一块末帧相同。

## 复核实测

```bash
python scripts/studio.py play --all --output runs/selected
python scripts/studio.py play --all --mode interactive --output runs/interactive
python scripts/studio.py audit --selected runs/selected --interactive runs/interactive --output runs/validation.csv
```

`selected` 使用原项目筛选过的配置。`interactive` 对弦乐启用反馈端口，对击打使用另一组握持参数，对气鸣使用候选供气模型。古典吉他在两轮均走同一条自由接触路径。两轮各 72 件，全部满足激励峰值大于 1e−8、静止峰值不大于 1e−10、采样数匹配且无非有限值。古典吉他触头峰值力 1.914 N，抬高后为 0 N。审计重新读取 288 份原始 WAV，检查哈希、帧数、数据类型、峰值和激励轨迹。记录见[校验表](../catalog/validation.csv)。

本次运行环境为 macOS arm64、Python 3.12、OpenUSD 26.11、NumPy 2.5.5、SciPy 1.18.1。跨平台重算时，浮点舍入或 WAV 文件头可能影响哈希。上述试验验证可激励性和静默对照。机器人能否到位、音准、实录音色相似度和合奏同步需要各自的试验。规格中的 `historical` 对应原 Studio 留档，含来源链接。71 件中 32 件采用候选改动，保留原配置的 39 件仍可运行。古典吉他单列。该字段和本次试奏成绩分开统计。

## 维护者从快照重建

源快照为 `ResonantLab/release/IsaacSim-Studio`。保留 `Lab/Assets` 与 `Lab/Runtime` 的 71 件组合，古典吉他单独配对 `Assets` 与 `Runtime`。缺失上游输入时，可以使用仓内目录和已生成的包。输出指定尚不存在的文件。

```bash
S=../ResonantLab/release/IsaacSim-Studio
python scripts/assets.py build --source "$S" --output ../ResonantLab-Packs/check-instruments.zip
python scripts/studio.py build --source "$S" --output ../ResonantLab-Packs/check-studio.zip
python scripts/web.py --build ../ResonantLab/assets --pack ../ResonantLab-Packs/check-web.zip
```

仅当审查新源快照时，使用 `assets.py index --source` 重建规格，使用 `studio.py build --update-lock` 或 `web.py --build … --update-lock` 更新对应信任清单。校验和可检测文件差异，来源可信度需独立核实。更新时需重跑全量测试，核对[原始授权说明](../catalog/licenses/NOTICE.txt)和[弓弦测量署名](../catalog/licenses/runs/bowed/NOTICE.md)。内部研究快照尚未获得整体对外再分发许可。


## 为什么同一件乐器有两个求解器校验值

归档 USDZ 记录生成资产时的求解器摘要。分发包中的两个运行时各移除了一处目录元数据中的内部文档地址，求解器代码及原始 USDZ 保持不变。[加载器](../scripts/studio.py)先核对原始绑定，再核对分发包的文件清单和运行时摘要，只在当前 USD 会话层设置经过核对的值。输出中的 `solver_sha256` 与 `runtime_sha256` 分别对应原始和分发版本。可用[元数据测试](../tests/test_studio_metadata.py)检查校验规则。
