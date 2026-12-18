# 《D 大调卡农》八重奏复核指南

[逐席实测](performance.md) · [演奏技法](technique.md) · [乐谱改编与机器人来源](ensemble-notice.md)

全曲 194 秒。想听完整合奏，只需下载分轨包并运行 `sound`。想查机器人某一拍的肩、肘、腕位置，使用动作包。想从其他角度观察演奏，使用舞台包。

## 按需运行

在仓库根目录使用 Python 3.12。以下四项复核均可在 CPU 上运行，无需安装 Isaac Sim。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[assets]'
python scripts/octet.py check
```

`check` 只读仓内清单，核对八席的工位、URDF、动作回读、分轨和舞台图层之间的散列记录，以及 [33 个镜头](../reports/shots.json)的帧区间。输出 `local index only` 表示尚未检验外部压缩包。

把需要的 ZIP 原样放到仓库同级目录 `ResonantLab-Packs/`。下表各行可独立运行，命令均接在 `python scripts/octet.py` 之后，输出路径相对于 `runs/octet/`。

| 命令 | 压缩包与内容清单 | 输出和验收 |
|---|---|---|
| `sound` | [octet-sound.zip](../tasks/octet/sound.lock.json) · 八条单声道分轨、混音参数 | 打开 `sound/Canon.wav`。确认 `byte_identical` 为 `true`，表示重混文件与归档 WAV 逐字节一致。 |
| `motion` | [octet-motion.zip](../tasks/octet/motion.lock.json) · 机器人网格、工位、驱动目标、单席物理场景和回读 | 查看 `motion/measured.md` 和 `motion/measured.json`。程序从连杆位姿反解关节角，核对完整性、限位统计与[原始测量](../reports/mechanics.md)。 |
| `stage` | [octet-stage.zip](../tasks/octet/stage.lock.json) · 场馆、镜头、八席动画图层 | 打开 `stage/stage/Octet.usda`。程序检查 USD 组合、时基和八个工位节点。选相机 `/Concert/Cameras/Performance` 查看编排镜头。 |

```bash
python scripts/octet.py sound
python scripts/octet.py motion
python scripts/octet.py stage
```

程序校验压缩包及成员的 SHA-256，保留已有输出。换包位置可加 `--packs 路径`，重复同一项时用新目录，如 `--output runs/second`。若只需听马林巴，分轨在 `runs/octet/sound/sound/marimba.audio.npy`，采样率 48 kHz。

## 从一帧画面追到实际动作

马林巴第一个特写从第 368 帧开始。动作和音频均从零计数，画面每秒 48 帧，每帧对应 1,000 个音频采样点。运行 `motion` 后，在仓库根目录执行下例，可取得右肘相对肩关节在琴体坐标系中的横向、前后和竖直偏移，单位为毫米。

```python
import json
from pathlib import Path
import numpy as np

seat = Path("runs/octet/motion/concert")
i = 368
with np.load(seat / "out/marimba.npz", allow_pickle=False) as data:
    links = data["links"].tolist()
    xyz = data["poses"][i, :, :3]
    delta = xyz[links.index("right_elbow_link")] - xyz[links.index("right_shoulder_roll_link")]
rig = json.loads((seat / "rigs/marimba.json").read_text())
R = np.asarray(rig["instrument_world"])[:3, :3]
print(f"{i / 48:.3f} s, 音频样本 {i * 1000}", np.linalg.solve(R, delta) * 1000)
```

将 `i` 换成相邻帧可观察肩肘如何随落槌变化。接触时刻另查[槌头记录](../reports/marimba.verified.json)，对照[抬高 8 厘米的落空试验](../reports/marimba.free_air.json)。画面中槌头与音板重叠不足以判断是否击响。

## 动作怎样产生声音

八席沿同一份时间安排独立运行。马林巴使用 G1 派生模型，其余七席使用 H2 PLUS 派生模型。Isaac Sim 中的 CPU PhysX 在固定骨盆、重力和自碰撞约束下以 240 Hz 推进机器人，每秒回读 48 次实际连杆位姿。随后按工位变换把姿态映射到乐器，离线计算接触与振动。

| 声部 | 从回读中提取的激励 | 检查重点 |
|---|---|---|
| 小提琴、中提琴、大提琴 | 弓毛运动、弓弦接触和左手按弦位置 | 摩擦、换弦、指压与持续振动 |
| 古典吉他、电贝斯、竖琴 | 指垫接近、压弦与脱离 | [目标弦、适用的品位和发声结果](../reports/plucked.json) |
| 三角钢琴、马林巴 | 指端压入量驱动琴键，腕部运动带动槌头 | [实际撞击后的谱峰](../reports/strikes.json)和对应振动 |

混音按[固定的左右声道增益与总增益](../reports/mix.json)叠加八条仿真分轨。撤去激励、触到目标、音高符合预期和音色接近实录是不同的检查项。

## 复核范围

- 动作包复核已有物理回读。速度由相邻回读帧估算，可能遗漏两帧之间的瞬时峰值。[自碰撞记录](../tasks/octet/reach.json)来自机器人碰撞代理，[席间检查](../reports/interseat.json)使用包围盒，均不能排除所有可见网格穿插。
- 分轨包可以重建混音。要从新动作重新生成八条声音，还需原实验中的各席接触映射和声学求解流程。现有乐器反力尚未实时回传全部关节，八席也未验证靠观察指挥自主同步。
- 舞台包重放已求得的运动，声音单独保存。仓内另附 [PhysX 单席驱动](../examples/isaac/drive.py)和 [RTX 取景](../examples/isaac/film.py)示例，依赖独立配置的 Isaac Sim 环境。上述三个包的校验不包含重新仿真或渲染。
