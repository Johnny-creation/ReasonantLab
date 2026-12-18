# ReasonantLab 研究样机的使用范围

本目录是内部实验快照。自建代码、几何、纹理、降阶矩阵与录制的仿真结果暂未授予对外再分发许可。开源前需由项目权利人确定代码和资产的授权范围。文献中的物理参数与本项目自行估计、拟合的参数在各项技术说明中分列。

- 浏览器预览使用 Three.js，随包保留 [MIT 许可和署名](resonantlab/THREE-LICENSE.txt)。
- 弓弦外部对照中的实验数据归 Lampis 等作者所有，见[原始来源、修改说明及 CC BY 4.0 署名](docs/attribution/bowed.md)。测量文件只供对照，不进入发声计算。
- 归档不包含第三方商业曲谱、实录、演奏者形象、操作系统字体或 Isaac Sim 安装包。依赖环境使用各自发行的许可证。导出几何使用 OpenUSD，浏览器预览仅为原始几何的网格派生。
- Robert Mores 于 2021 年发布的[琴桥测量档案](https://doi.org/10.5281/zenodo.4604577)采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本包保留由实测锤力、加速度和麦克风数据计算的传递函数及拟合结果，见[机械导纳](docs/bridgefit.zh.md)与[近场](docs/nearfield.zh.md)中的转换说明和出处。原始测量文件不随包分发。
- 三角铁实测值改编自 Mariana Domnica Stanciu、Silviu Marian Nastac、Voichita Bucur、Mihai Trandafir、Gheorghe Dron 和 Alina Maria Nauncef（2022）的[研究](https://doi.org/10.3390/app12126275)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。图表读数经过数字化，详见[对照与归属](docs/barfit.zh.md)。
- 本次增补中，钟、簧舌、竖笛与闭管的尺寸或频率对照见[固体发声](docs/chimes.zh.md)及[刃口乐器](docs/fipple.zh.md)。指甲滑动速度和归一化均方根取自[原文图 2 的数字化读数](docs/axial.zh.md)。这些数值只供内部研究复核。归档不包含其论文、录音、博物馆照片或第三方模型。公开分发前需逐项核对原始资料许可。
- 八席《D 大调卡农》的制谱、改编及两类机器人网格，见[作品及机器人来源与许可](docs/ensemble-notice.md)。[独立资产清单](catalog/README.md)另列各包出处。
