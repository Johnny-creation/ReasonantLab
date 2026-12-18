<p align="center">
  <img src="docs/media/resonantlab.svg" width="100%" alt="ReasonantLab"><br>
  <img src="docs/media/concert.jpg" width="100%" alt="仿真音乐厅舞台上的机器人乐团">
</p>

<p align="center"><b>面向机器人演奏的物理乐器仿真库</b></p>

<p align="center"><a href="#乐器图鉴">乐器图鉴</a> &nbsp;·&nbsp; <a href="#快速开始">快速开始</a> &nbsp;·&nbsp; <a href="README.md">English</a></p>

## 从动作到声音

拨弦、运弓、敲击和吹奏，都是向乐器传递能量的方式。ReasonantLab 根据机器人动作产生的接触力或吹奏时的气流变化，计算琴弦、鼓膜、音条或空气柱的振动，生成声音。

触弦的位置、落槌的力度和吹奏时的气流速度都会影响起音和音色。乐器的尺寸、材料和张力影响音高，琴体与管腔的共鸣让某些频率更突出，阻尼影响余音的长短。

<p align="center">
<a href="catalog/violin/README.md" title="小提琴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/violin.jpg"><img src="docs/media/octet/violin.gif" width="24%" alt="小提琴"></picture></a>
<a href="catalog/viola/README.md" title="中提琴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/viola.jpg"><img src="docs/media/octet/viola.gif" width="24%" alt="中提琴"></picture></a>
<a href="catalog/cello/README.md" title="大提琴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/cello.jpg"><img src="docs/media/octet/cello.gif" width="24%" alt="大提琴"></picture></a>
<a href="catalog/harp/README.md" title="竖琴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/harp.jpg"><img src="docs/media/octet/harp.gif" width="24%" alt="竖琴"></picture></a><br>
<a href="catalog/classical_guitar/README.md" title="古典吉他 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/guitar.jpg"><img src="docs/media/octet/guitar.gif" width="24%" alt="古典吉他"></picture></a>
<a href="catalog/electric_bass/README.md" title="电贝斯 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/bass.jpg"><img src="docs/media/octet/bass.gif" width="24%" alt="电贝斯"></picture></a>
<a href="catalog/marimba/README.md" title="马林巴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/marimba.jpg"><img src="docs/media/octet/marimba.gif" width="24%" alt="马林巴"></picture></a>
<a href="catalog/grand_piano/README.md" title="三角钢琴 · 查看乐器"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/piano.jpg"><img src="docs/media/octet/piano.gif" width="24%" alt="三角钢琴"></picture></a>
</p>

## 乐器图鉴

乐器库收录 **72 件乐器**，分为 **7 类**。每件乐器都可以独立加载，`.usdz` 文件包含几何、材质和碰撞体。G1 和 H2 机器人的连杆与关节由 `.urdf` 文件描述。

<p align="center">
<a href="catalog/README.md"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/instruments.png">
  <img src="docs/media/instruments.gif" width="100%" alt="72 件乐器轮播，点击查看完整图鉴">
</picture></a>
</p>

| 类别 | 件数 | 代表乐器 |
| :--- | ---: | :--- |
| [拉弦](catalog/families/bowed.md) | 8 | 小提琴、大提琴、二胡 |
| [拨弦与击弦](catalog/families/plucked.md) | 12 | 古典吉他、琵琶、竖琴 |
| [键盘与自由簧](catalog/families/keys.md) | 8 | 三角钢琴、手风琴、口琴 |
| [气鸣](catalog/families/winds.md) | 16 | 长笛、单簧管、葫芦丝 |
| [铜管](catalog/families/brass.md) | 4 | 小号、圆号、长号 |
| [鼓与打击](catalog/families/percussion.md) | 17 | 定音鼓、镲、三角铁 |
| [条板与钟](catalog/families/bars.md) | 7 | 马林巴、颤音琴、管钟 |

在本地打开 `catalog/gallery.html`，可左右滑动、暂停轮播或切换视角。

## 快速开始

用 Python 3.12 在 CPU 上运行单弦和敲击实验，无需安装 Isaac Sim。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python scripts/experiment.py all
python scripts/experiment.py all --check-only
```
