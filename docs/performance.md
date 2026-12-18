# 一次落槌，三种测量

[复核指南](octet.md) · [回到首页](../README.md)

《D 大调卡农》改编为八席，速度为每分钟 72 拍，全长 3 分 14 秒。服务器用 Isaac Sim 的 CPU PhysX 分席计算机器人运动。声学求解器读取实际位姿，离线计算乐器响应。最终的 RTX 画面和混音使用同一份时间表。

## 先看演奏动作

第 368 帧，右肘相对右肩向前 48.7 mm、向外 67.3 mm、向下 169.3 mm。以竖直向下为零，在乐器前后方向的竖直平面内测量上臂的前抬角。首个特写的中位数为 **18.8°**，快速换区特写为 **−9.3°**。后一个片段右肘仍会退到肩后，横向偏移中位数为 124.8 mm。这个角描述上臂方向，与单个肩电机转角有别。

[从关节回读重算](../tasks/octet/posture.py) · [两个片段的分布](../reports/posture.json) · [手臂和琴体表面检查](../reports/marimba.surface1.json) · [槌杆间隙近似](../reports/marimba.shaft.json)

## 落点、音板和分轨

| 检查方式 | 三角钢琴 | 马林巴 |
|---|---:|---:|
| 目标通道触发 | 408 / 408 | 319 / 319 |
| 机械位移最强局部谱峰，Hann 窗 | 408 / 408 | 205 / 319 |
| 同一位移，Blackman–Harris 窗 | 408 / 408 | 319 / 319 |
| 乐器整条分轨，Hann 窗 | 341 / 408 | 224 / 319 |
| 原动作整体抬高 8 厘米 | 静音 | 静音 |

**落点。** [马林巴记录](../reports/marimba.verified.json)按目标音板、起音前后 52 ms、接触峰值超过 0.01 N 匹配。319 次目标之外还有两组轻微接触，最大约 0.125 N。连续接触中的反弹另见[接触区间](../reports/marimba.episodes.json)。钢琴按[对应键的记录](../reports/piano.verified.json)核对。抬高对照保持原有腕部动作，见[马林巴](../reports/marimba.free_air.json)和[钢琴](../reports/piano.free_air.json)。

**机械振动。** 取首触后 10 ms 开始的 130 ms 位移，采样率 2,400 Hz。两种窗在 65 Hz 至奈奎斯特频率 1,200 Hz 之间盲搜局部强峰，再与目标比较，误差不超过 30 音分计入。马林巴位移的全频强峰都低于 65 Hz，低频能量泄漏会影响判读。改分析窗只改变测量结果，未改写声音。钢琴有三个接近奈奎斯特频率的目标，位移采样对更高频响应的分辨能力有限。[逐音对照](../reports/resonance.json)

**声音。** 在每件乐器独立的 48 kHz 分轨上，从接触后 12 ms 开始取最多 100 ms，在下一次计划起音前 6 ms 截断。搜索 65–8,000 Hz 的最强局部峰，再和目标比较。先前音符的余振、同时发声或较强泛音都可能影响它。这个数字不能直接解释为错音数。[分轨强峰](../reports/strikes.json)

## 其他六席

| 乐器 | 实际动作 | 音高观测 | 仍需关注 |
|---|---|---|---|
| [小提琴](../reports/violin.paired.json) | 弓与按弦联合匹配 291/291 | 基频 267/291 | 基频与最强分音的判读有差异 |
| [中提琴](../reports/viola.paired.json) | 联合匹配 172/186 | 基频 140/186 | 左手按弦和低置信度音符 |
| [大提琴](../reports/cello.paired.json) | 联合匹配 294/298 | 基频 229/298 | 换弓时的倍频和软垫实际支撑 |
| [古典吉他](../reports/guitar.thumb.json) | 目标触弦 273/274，品位正确 266 次 | 触弦且品位、谱峰同时符合 212/274 | 第 21 秒漏拨一次，拇指贴近琴颈仍需测力 |
| [电贝斯](../reports/plucked.json) | 目标触弦 225/225 | 触弦且品位、谱峰同时符合 225/225 | 非目标弦余振和听感 |
| [竖琴](../reports/harp.digits.json) | 左食指 78 次、右食指 52 次、右中指 31 次 | 触弦且谱峰符合 148/161 | 13 次未检出匹配谱峰 |

弓弦组用归一化自相关估计基频，容差 ±50 音分。拨弦组联合检查接触和目标频率附近的谱峰，容差 ±30 音分。两种方法不能合并为全乐队的成功率。弓弦成片选用小提琴候选动作和中提琴、大提琴原动作。[动作参考和试奏选择](technique.md) · [拨弦记录](../reports/plucked.json)

## 验证范围

八席共 4,264,896 个驱动关节采样，按[既定容差](../tasks/octet/reach.json)核对角度与速度，未发现采样超限。各席独立运行，固定骨盆，按 240 Hz 推进物理，每秒记录 48 个姿态。手指硬壳、动态弦网和席间包围盒检查各自覆盖不同几何体。采样结果不能排除帧间穿插或证明实时双向接触成立。马林巴采用固定握槌，压弦、运弓与敲击的声学反作用尚未完整回传各关节。

[运动测量](../reports/mechanics.md) · [席间检查](../reports/interseat.json) · [33 个镜头](../reports/shots.json) · [全片解码与音画对齐](../reports/delivery.json)

按[复核指南](octet.md)解出动作包和声音包后，在仓库根目录运行以下命令。最后一项生成可单独携带的八轨 HTML，保留 176–184 秒的相对增益和声像。试听用 16 位量化，混音校验用原始浮点分轨。

```bash
python tasks/octet/posture.py
python tasks/octet/strikes.py --dest runs/octet/peaks.json
python tasks/octet/resonance.py --traces runs/octet/sound/sound --dest runs/octet/modes.json
python tools/listening_room.py --output runs/octet/listen.html
```
