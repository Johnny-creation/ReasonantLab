# 乐器索引 · Instrument catalog

[使用说明](../docs/assets.md) · [机器可读清单](instruments.json)

[拉弦 8](families/bowed.md) · [拨弦与击弦 12](families/plucked.md) · [键盘与自由簧 8](families/keys.md) · [气鸣 16](families/winds.md) · [铜管 4](families/brass.md) · [鼓与打击 17](families/percussion.md) · [条板与钟 7](families/bars.md)

点击乐器名查看特写和独立加载命令。网格数统计可见网格，碰撞图元可能包含代理形状。

| 乐器 | ID | 输入 | 可见网格 | 碰撞图元 | 当前边界 |
|---|---|---|---:|---:|---|
| [板胡](banhu/README.md) | `banhu` | tool | 192 | 188 | 木板横向弯曲刚度仍为等效估计，需用扫频测量验证板厚与木纹。没有独立实录文件。 |
| [大提琴](cello/README.md) | `cello` | tool | 102 | 60 | 低行程的倍频占优仍需用弓力和弦速传感数据区分。留出 42 对的 48 带距离中位数 0.583 → 0.585。 |
| [低音提琴](double_bass/README.md) | `double_bass` | tool | 203 | 167 | 实录与模拟的第二分音分配不一致，尾柱到地板的能量路径未测。留出 47 对的 48 带距离中位数 0.629 → 0.478。 |
| [二胡](erhu/README.md) | `erhu` | tool | 57 | 52 | 仍需复核第四与第五分音的比例，膜预紧与弓毛速度不能由单个音反演。留出 9 对的 48 带距离中位数 0.731 → 0.671。 |
| [高胡](gaohu/README.md) | `gaohu` | tool | 50 | 46 | 参考琴六角筒，模型圆筒。实录相对标准定弦有偏移，不能等同于同琴测量。留出 10 对的 48 带距离中位数 0.332 → 0.398。 |
| [中提琴](viola/README.md) | `viola` | tool | 115 | 65 | 中频仍受桥脚约束影响，未与同一演奏者全弦弓压序列匹配。留出 3 对的 48 带距离中位数 0.637 → 0.602。 |
| [小提琴](violin/README.md) | `violin` | tool | 112 | 62 | 琴桥高频共振峰和肩托边界还缺同一把琴的导纳测量。留出 5 对的 48 带距离中位数 0.526 → 0.526。 |
| [中胡](zhonghu/README.md) | `zhonghu` | tool | 76 | 72 | 较高分音偏差仍大，膜面各向异性和琴码质量需独立测量。留出 6 对的 48 带距离中位数 0.497 → 0.469。 |
| [古典吉他](classical_guitar/README.md) | `classical_guitar` | tool | 286 | 286 | 固定琴体。弦钮几何为静态，琴头新版仅做局部碰撞复核。单音夹具成绩不代表机器人完成曲目。 |
| [电贝斯](electric_bass/README.md) | `electric_bass` | tool | 95 | 119 | 实录突出第四分音，拾音器位置变化不足以解释全部音色差异。留出 2 对的 48 带距离中位数 0.370 → 0.364。 |
| [电吉他](electric_guitar/README.md) | `electric_guitar` | tool | 262 | 224 | 有限拾音位置已进入感应电压计算，实际琴的负载电容、音箱及拾音高度未核实。留出 3 对的 48 带距离中位数 0.594 → 0.579。 |
| [古琴](guqin/README.md) | `guqin` | tool | 96 | 82 | 龙池与凤沼仍按等效孔颈分流，分腔与纳音结构需同琴测量。没有独立实录文件。 |
| [古筝](guzheng/README.md) | `guzheng` | tool | 189 | 184 | 各琴码左右弦段的摩擦滑移与按弦力尚缺实测。留出 41 对的 48 带距离中位数 0.616 → 0.602。 |
| [竖琴](harp/README.md) | `harp` | tool | 320 | 313 | 34 弦共用音板模型，端部口辐射与琴颈支承未单独校准。留出 27 对的 48 带距离中位数 0.585 → 0.580。 |
| [曼陀林](mandolin/README.md) | `mandolin` | tool | 144 | 115 | 复弦小失谐受实际弦径和拨点影响，低行程未覆盖全指板。留出 3 对的 48 带距离中位数 0.746 → 0.763。 |
| [琵琶](pipa/README.md) | `pipa` | tool | 81 | 73 | 曲背只保留法向运动，横向运动和真实指甲角度未知。没有独立实录文件。 |
| [钢弦木吉他](steel_guitar/README.md) | `steel_guitar` | tool | 243 | 211 | 拨片与琴弦的倾角和速度未在同一把琴上独立测量。留出 105 对的 48 带距离中位数 0.571 → 0.566。 |
| [尤克里里](ukulele/README.md) | `ukulele` | tool | 83 | 78 | 琴桥与薄板只匹配一个拨点，换木材和弦组还需重测。留出 3 对的 48 带距离中位数 0.334 → 0.300。 |
| [扬琴](yangqin/README.md) | `yangqin` | tool | 1022 | 1020 | 实录音高低于标准 C4，另测同录音预张力。琴竹的实际刚度、左右击弦位置未核实。留出 17 对的 48 带距离中位数 0.470 → 0.490。 |
| [中阮](zhongruan/README.md) | `zhongruan` | tool | 79 | 85 | 缺持琴边界下的面板振型和各品位扫频。留出 19 对的 48 带距离中位数 0.410 → 0.392。 |
| [编钟](bianzhong/README.md) | `bianzhong` | tool | 242 | 1030 | 实录为连续音阶，钟号、敲击面未配准 |
| [钟琴](glockenspiel/README.md) | `glockenspiel` | tool | 458 | 692 | 4 kHz 附近实录分音不能由槌头优化替代 |
| [卡林巴琴](kalimba/README.md) | `kalimba` | tool | 25 | 34 | 实录为同名 A4 的有损预览，未核同琴 |
| [马林巴琴](marimba/README.md) | `marimba` | tool | 348 | 641 | 同型号异槌条件仅作外部对照，拟合改善很小 |
| [管钟](tubular_bell/README.md) | `tubular_bell` | tool | 131 | 126 | 塔钟机构与乐队管钟不能等同 |
| [颤音琴](vibraphone/README.md) | `vibraphone` | tool | 511 | 648 | 制音与开关相位未同步，主窗距离上升 |
| [木琴](xylophone/README.md) | `xylophone` | tool | 488 | 652 | 单音 G4 距离变化小，未验证所有条板 |
| [巴松管](bassoon/README.md) | `bassoon` | air | 269 | 266 | 压力及泄漏扫描有新失稳，绝对管长与簧片参数仍混杂。 |
| [单簧管](clarinet/README.md) | `clarinet` | air | 275 | 130 | 改变簧片弹性、唇力和泛音键。补充样本频带距离微升。 |
| [英国管](cor_anglais/README.md) | `cor_anglais` | air | 172 | 200 | 六条同档文件均保持稳定同音，音差中位数从11.1增至14.7音分。调整还需独立验证。 |
| [竹笛](dizi/README.md) | `dizi` | air | 69 | 53 | F调梆笛模型对A调曲笛录音，不能视为同制式。膜孔封堵与材料黏弹性需补测。 |
| [长笛](flute/README.md) | `flute` | air | 149 | 109 | 按吹孔遮挡及指孔过渡共六组测试，补充压力档位的音准稳定性下降。 |
| [管子](guanzi/README.md) | `guanzi` | air | 17 | 9 | 补充一份存在严重倍频或换区冲突，需核实簧片振动和录音音名。 |
| [葫芦丝](hulusi/README.md) | `hulusi` | air | 85 | 80 | 主窗实录调别不符。重叠音区11窗均在25音分内，圆角补充拟合在弱奏退步。 |
| [双簧管](oboe/README.md) | `oboe` | air | 211 | 112 | 压力与唇力扫查出现新失稳，需复测高频及换区。 |
| [陶笛](ocarina/README.md) | `ocarina` | air | 10 | 9 | 额外供气阻力使主窗低约4音分。缺同器多力度配对。 |
| [排箫](panpipes/README.md) | `panpipes` | air | 106 | 126 | Siku排型不同，三条实录音差仍均超25音分。管长测量另列。 |
| [短笛](piccolo/README.md) | `piccolo` | air | 112 | 167 | 1.75与1.90倍口压之间出现倍频跳变，需区分超吹与估计混淆。另24份文件缺力度。 |
| [竖笛](recorder/README.md) | `recorder` | air | 16 | 14 | 现代竖笛与馆藏制式不同。两个重叠音频带距离下降，但馆藏八指法一项超出25音分。 |
| [萨克斯管](saxophone/README.md) | `saxophone` | air | 219 | 220 | 八度键开度单独扫查，补充文件的稳定同音数减少。 |
| [笙](sheng/README.md) | `sheng` | air | 134 | 111 | 主窗实录无管序，二次谐波占优。第7管另列三个窗口，未匹配吹压。 |
| [唢呐](suona/README.md) | `suona` | air | 24 | 18 | 高压换区，补充八份文件仅三份稳定近邻，未测多方向辐射。 |
| [洞箫](xiao/README.md) | `xiao` | air | 34 | 23 | 仅两份补充同档文件，频带中位距离增加。 |
| [圆号](horn/README.md) | `horn` | air | 123 | 145 | 固定唇张力比较四种遮挡。降三半音仍未测得稳定基频，无多方向真值。 |
| [长号](trombone/README.md) | `trombone` | air | 36 | 17 | 185 mm定管与连续滑动分测。降三半音后仍有超过60音分偏差。 |
| [小号](trumpet/README.md) | `trumpet` | air | 64 | 38 | 10档压力中高次谐波能量未持续上升。降三半音对比为C调小号，规格不同。 |
| [大号](tuba/README.md) | `tuba` | air | 115 | 109 | 压力扫查有新增拒判。原始声压非零，不能直接当作无声。 |
| [手风琴](accordion/README.md) | `accordion` | tool | 148 | 302 | 推拉发声分开，单簧泄漏量待测 |
| [击弦古钢琴](clavichord/README.md) | `clavichord` | tool | 912 | 905 | 原起音窗的基频未能稳定判定。持续段读数单列，仍需对齐实物按键深度。留出 7 对的 48 带距离中位数 0.548 → 0.552。 |
| [三角钢琴](grand_piano/README.md) | `grand_piano` | tool | 1275 | 3019 | C4 不能代表全键盘尤其低音区的复弦拍频。留出 15 对的 48 带距离中位数 0.404 → 0.420。 |
| [口琴](harmonica/README.md) | `harmonica` | air | 51 | 189 | 等效口腔容积独立扫描。补充实录缺力度，稳定近邻减少一份。 |
| [大键琴](harpsichord/README.md) | `harpsichord` | tool | 922 | 913 | 拨片厚度和外伸量仍需用回键再拨核对。留出 4 对的 48 带距离中位数 0.873 → 0.873。 |
| [口风琴](melodica/README.md) | `melodica` | air | 112 | 335 | 主窗单音可用。补充同乐器文件不足，暂不能判断多音泛化。 |
| [管风琴](pipe_organ/README.md) | `pipe_organ` | tool | 495 | 562 | 仅一档音栓，无额外录音交叉验证 |
| [立式钢琴](upright_piano/README.md) | `upright_piano` | tool | 1515 | 2207 | 槌毡压缩与触键速度尚未分离，多力度数据不足。留出 4 对的 48 带距离中位数 0.701 → 0.718。 |
| [低音大鼓](bass_drum/README.md) | `bass_drum` | tool | 97 | 110 | 实录为鼓槌，踏板击打与该激励不同 |
| [卡洪鼓](cajon/README.md) | `cajon` | tool | 20 | 59 | 试验频谱距离缩小但主峰反向偏至 138 Hz，包络距离升高 |
| [响板](castanets/README.md) | `castanets` | tool | 7 | 450 | 实物开角与握持阻尼未量测 |
| [对镲](clash_cymbals/README.md) | `clash_cymbals` | tool | 80 | 70 | 主峰仍约 316 Hz，包络距离略升高 |
| [非洲手鼓](djembe/README.md) | `djembe` | tool | 210 | 230 | 底口与鼓面拾音未分离，附加异型录音略退步 |
| [大锣](gong/README.md) | `gong` | tool | 18 | 13 | 锣径和转肩轮廓不详，主峰偏高 |
| [踩镲](hi_hat/README.md) | `hi_hat` | tool | 72 | 66 | 开闭状态需分别对照，脚踩高频与闭合残响偏弱 |
| [沙锤](maracas/README.md) | `maracas` | tool | 12 | 46 | 补充样本为异型沙锤，填充量未匹配 |
| [木鱼](muyu/README.md) | `muyu` | tool | 83 | 313 | 开缝曲线与壁厚未量测 |
| [小锣](small_gong/README.md) | `small_gong` | tool | 10 | 8 | 锣心厚度梯度未量测，主峰偏低 |
| [小军鼓](snare/README.md) | `snare` | tool | 75 | 67 | 主窗改善但附加录音中位距离上升超过 0.005 |
| [吊镲](suspended_cymbal/README.md) | `suspended_cymbal` | tool | 41 | 38 | 不同部位的高阶模态分布仍不稳定 |
| [铃鼓](tambourine/README.md) | `tambourine` | tool | 48 | 84 | 拍击和摇动应分开，铃片高频不足 |
| [堂鼓](tanggu/README.md) | `tanggu` | tool | 36 | 174 | 谱峰仍约低 12 Hz，鼓皮厚度和张力不可由单段音频唯一辨识 |
| [定音鼓](timpani/README.md) | `timpani` | tool | 57 | 52 | 主峰约 188 Hz，参考约 170 Hz，包络距离略增 |
| [通鼓](tom_tom/README.md) | `tom_tom` | tool | 66 | 72 | 附加样本跨型号，须按实鼓规格重新配对 |
| [三角铁](triangle/README.md) | `triangle` | tool | 6 | 3 | 48 带改善但粗频带偏差变大，强峰与实录不符 |
