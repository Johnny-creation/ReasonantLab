# 从乐器到演奏实验

[回到首页](../README.md) · [资产包说明](assets.md) · [复现合奏](octet.md)

## 一件乐器怎样进入实验

```mermaid
flowchart LR
  I[乐器规格与几何] --> R[演奏工位]
  B[机器人 URDF] --> R
  R --> D[关节驱动与位姿回读]
  D --> S[接触与振动求解]
  T[虚拟拨力或敲击] --> S
  S --> A[分轨与物理状态]
  D --> V[实验复核]
  A --> V
  D --> U[舞台动画]
  S --> U
```

**资产**记录几何、材料、输入和坐标。**机器人**记录关节轴、质量、驱动范围与碰撞代理。**工位**描述乐器和机器人相对位置。**任务**描述干预、观测与验收。**实测记录**保留用于复核的数值和输入散列。

以小提琴为例，可以顺序查看[乐器](../catalog/violin/asset.json)、[机器人](../robots/h2_detailed/robot.json)、[工位](../rigs/octet/violin.json)、[动作判据](../tasks/octet/reach.json)、[左手末节检测](../reports/violin.release48.json)与[混音参数](../reports/mix.json)。所有位置以米计，角度用弧度。腕和指节姿态四元数为 xyzw。音频时间通过样本号除以 48,000 对齐动作。

[Gym-Anything Robotics](https://github.com/gym-anything/robotics) 将机器人、装配与任务分开管理。[打击任务的验收代码](https://github.com/gym-anything/robotics/blob/main/benchmarks/roboworld/environments/percussion/tasks/melody/verifier.py)提示我们将测量程序与控制入口分开。这里还保留声音、载荷和撤去激励的对照。[MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) 提供单模型目录和来源记录的范例。[RoboPianist](https://github.com/google-research/robopianist) 展示了如何把程序安装和任务数据准备分别说明。三个项目是组织方式参考，未作为本仓库依赖。

## 原始工作区与项目入口

原始实验保留在原位。以下以工作区为根，相对路径便于回溯。仓库可独立运行两组基础实验，其余数据按使用场景分发。

| 原始区域 | 仓内入口 | 保留范围 |
|---|---|---|
| `ResonantLab/resonantlab` | [核心代码](../resonantlab/) | 物理求解、测量和交互实现，以及对应的第三方署名 |
| `ResonantLab/docs`、`runs`、`tools` | [声学专题](research.md) | 选取可说明测量来源、调参和留出结果的实验，独立保留校准脚本 |
| `ResonantLab/release/IsaacSim-Studio` | [乐器索引](../catalog/README.md) | 每件资产分开记录，求解器、USDZ 和网页数据单独打包 |
| `outputs/Truth-Solo` | [吉他控制](solo.md) | 起音、持续支撑和换指汇总，逐音数据与整曲媒体保留在原实验 |
| `outputs/Canon-stage/IsaacSim/Embodied` | [合奏](octet.md) | 两种机器人，八个工位，三种可选复核包，演奏片段 |
| `outputs/Carmen-no-winds-16` | [马林巴试段](../reports/carmen.json) | 16 小节的敲击开发测试，未组成完整乐队 |

## 扩展时保留哪些证据

1. 复制最接近的资产规格。为原始几何与每个派生文件单独记 SHA-256、来源、许可、尺寸和依赖。
2. 新增工位时直接引用资产和机器人。先检查静止、落空和受力三种情形，再记录关节命令与实际位姿。
3. 将拟合用录音和留出用录音分开。保存测点、采样率、力度、材料条件及选择规则。没有实录配对时明确记录缺口。
4. 让验收程序单独读取动作、载荷、振动和音频。初始接触与持续支撑分开统计，单独记录漏击、重复触发、相交和测不准的情形。
5. 目录规格变化后重新生成对应的包与清单，再从空目录复核。录音仅供测量，禁止由事件触发采样来替代物理发声。
