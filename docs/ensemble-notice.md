# ReasonantLab《D 大调卡农》八席演奏 · 来源与许可

## 使用范围

本候选包供项目内部评测。ReasonantLab 自建的乐器几何与材质、声学模型与求解代码、舞台与演奏编排、仿真音频等成果，尚未获得项目权利人授予的对外再分发许可。公开发布整包或单独发布上述成果前，须由权利人明确授权范围。第三方材料仍适用各自的许可，本说明不限制这些许可已授予的权利。

## 乐器与音频

八件乐器取自 ReasonantLab 的独立资产库，包括古典吉他、电贝斯、三角钢琴、马林巴、小提琴、中提琴、大提琴和竖琴。演出音频来自八个仿真声部的混合。吉他声学研究参考 Robert Mores（2021）的[古典吉他等乐器琴桥导纳测量档案](https://doi.org/10.5281/zenodo.4604577)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用。项目将相关测量用于计算传递函数和拟合参数。原始测量文件及外部演奏录音未随包分发。

## 乐谱与改编

Johann Pachelbel 作曲，*Canon per 3 Violini e Basso*。LilyPond 制谱 © 2015 Michael Fischer v. Mollard。谱源为 [The Mutopia Project，Mutopia-2015/09/02-2047](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=2047)，采用 [Creative Commons 署名 4.0 国际许可](https://creativecommons.org/licenses/by/4.0/)。原谱按现状提供，相关条款见[许可全文及免责说明](https://creativecommons.org/licenses/by/4.0/legalcode.en)。

本项目转录原谱的四声部音符，将速度从每分钟 55 个四分音符调至 72 个，改编为八席合奏，调整音区、分配声部、加入竖琴配声与尾声叠奏，并编排机器人动作。分享所用制谱或其改编时，请保留署名、谱源、许可链接和修改说明。

## 机器人模型

七席采用 [Unitree H2 PLUS](https://github.com/unitreerobotics/unitree_ros/blob/42af0795621533717003885bdcbe1c88266a1ce4/robots/h2_plus/H2_Plus.urdf) 的关节结构和可视网格，马林巴席采用 [Unitree G1 29 DoF Rev 1.0 with Inspire Hand FTP](https://github.com/unitreerobotics/unitree_ros/blob/42af0795621533717003885bdcbe1c88266a1ce4/robots/g1_description/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf)。项目对网格、手部比例、外壳材质和姿态进行了调整，并转换为 OpenUSD 场景。

上游 `unitree_ros` 仓库采用 [BSD 3-Clause](https://github.com/unitreerobotics/unitree_ros/blob/42af0795621533717003885bdcbe1c88266a1ce4/LICENSE)，条款全文附后。H2 PLUS 的 Sharpa 手部网格与 G1 的 Inspire 手部网格均来自该仓库。未查见这两组网格的独立授权声明，公开分发前仍需核实其权利范围。厂商及产品名称仅用于标明来源与兼容环境，不代表厂商、制谱者或数据作者认可本项目。本包不包含 NVIDIA Isaac Sim 安装程序，运行环境适用其自身许可。

### Unitree Robotics · 原始许可

```text
BSD 3-Clause License

Copyright (c) 2016-2022 HangZhou YuShu TECHNOLOGY CO.,LTD. ("Unitree Robotics")
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
