"""Generate instrument cards and family pages using the local Studio catalog."""
import argparse
import json
from pathlib import Path

CAT = Path(__file__).resolve().parents[1] / 'catalog'

# Order by playing mechanism, keeping related instruments together.
FAMILIES = {
    'bowed': ('拉弦', 'Bowed strings',
              'violin viola cello double_bass erhu zhonghu gaohu banhu'),
    'plucked': ('拨弦与击弦', 'Plucked and struck strings',
                'classical_guitar steel_guitar electric_guitar electric_bass mandolin ukulele '
                'pipa zhongruan guqin guzheng yangqin harp'),
    'keys': ('键盘与自由簧', 'Keyboards and free reeds',
             'grand_piano upright_piano clavichord harpsichord pipe_organ accordion harmonica melodica'),
    'winds': ('气鸣', 'Winds',
              'flute piccolo recorder dizi xiao panpipes ocarina hulusi sheng clarinet saxophone '
              'oboe cor_anglais bassoon guanzi suona'),
    'brass': ('铜管', 'Brass', 'trumpet horn trombone tuba'),
    'percussion': ('鼓与打击', 'Drums and percussion',
                   'timpani bass_drum snare tom_tom tanggu djembe cajon tambourine maracas '
                   'hi_hat clash_cymbals suspended_cymbal gong small_gong triangle castanets muyu'),
    'bars': ('条板与钟', 'Bars and bells',
             'marimba xylophone vibraphone glockenspiel tubular_bell bianzhong kalimba'),
}

NAMES = {
    'steel_guitar': 'Steel-string guitar', 'cor_anglais': 'English horn',
    'horn': 'French horn', 'saxophone': 'Alto saxophone', 'cajon': 'Cajón',
    'snare': 'Snare drum', 'hi_hat': 'Hi-hat', 'tom_tom': 'Tom-tom',
    'gong': 'Large gong', 'tubular_bell': 'Tubular bells',
}
INPUTS = {
    'N x 2 x 3, local metres': '双工具轨迹，乐器局部坐标（米）`N × 2 × 3`',
    'N x tools x 3, world metres': '工具轨迹，世界坐标（米）`N × 工具数 × 3`',
    'N x channels, supply': '供气与演奏控制 `N × 通道数`，首列为气压',
}

# Just two examples per model. The asset JSON lists all channels.
CONTROLS = {
    'violin viola cello double_bass': '弓速 bow_speed_m_s 弓力 bow_force_N',
    'erhu gaohu banhu zhonghu': '弓速 bow_speed_m_s 按弦力 finger_load_N',
    'classical_guitar steel_guitar electric_guitar': '触头半径 tool_0_radius_mm 摩擦系数 tool_0_friction',
    'electric_bass mandolin ukulele zhongruan': '拨点横坐标 pick_x_m 制音量 damping',
    'guqin': '按弦力 press_N 侧向力 side_N',
    'pipa guzheng': '左手压力 left_force_N 推弦力 push_N',
    'harp': '拨指半径 pick_radius_m 制音力 mute_N',
    'yangqin': '左竹硬度 left_hardness 右竹硬度 right_hardness',
    'grand_piano upright_piano': '第一键行程 key_01_m 延音踏板 sustain',
    'clavichord harpsichord': '第一键行程 key_01_m 末键行程 key_51_m',
    'pipe_organ': '风箱压力 bellows_pa 第一键行程 key_01_m',
    'accordion': '风箱速度 bellows_mm_s 首个风门 valve_1',
    'harmonica': '气压 pressure_pa 第一孔 mouth_1',
    'melodica': '气压 pressure_pa 首个气阀 valve_1',
    'flute dizi': '气压 pressure_pa 射流角度 angle_deg',
    'xiao panpipes piccolo': '气压 breath_Pa 射流角度 jet_angle_deg',
    'recorder': '气压 breath_pa 拇指孔开度 thumb_open',
    'ocarina': '气压 pressure_pa 气道开度 windway_open',
    'hulusi': '气压 pressure_pa 左副管开度 left_drone_open',
    'sheng': '气压 pressure_pa 第一管遮孔 cover_1',
    'clarinet saxophone oboe bassoon cor_anglais guanzi suona': '气压 pressure_pa 唇力 lip_force_n',
    'trumpet': '唇张力比 lip_tension_ratio 第一活塞 piston_1',
    'horn': '唇张力比 lip_tension_ratio 第一转阀角度 rotor_1_deg',
    'trombone': '唇张力比 lip_tension_ratio 滑管位移 slide_mm',
    'tuba': '唇张力比 lip_tension_ratio 第一活塞行程 piston_1_mm',
    'timpani snare gong': '左槌落距 left_drop_m 制音 mute',
    'bass_drum': '槌头高度比 beater_height_fraction 踏板行程 pedal_arc_m',
    'tom_tom tanggu djembe': '左侧落点半径比 left_radial_fraction 右侧落距 right_drop_m',
    'cajon': '接触硬度 hardness 响弦间隙 snare_gap_mm',
    'tambourine': '击打位移 tap_m 握持位移 frame_grip_m',
    'maracas': '手柄水平位移 grip_dx_m 手柄竖直位移 grip_dz_m',
    'hi_hat clash_cymbals': '前片倾角 front_tilt_rad 后片倾角 rear_tilt_rad',
    'suspended_cymbal small_gong': '落点半径比 radial_fraction 方位角 azimuth_rad',
    'triangle': '击打位置 arc_fraction 捏持力 pinch_N',
    'castanets': '行程 travel_mm 握持 grip',
    'muyu': '接触硬度 hardness 开口 opening',
    'marimba': '左槌落距 left_drop_m 右槌落距 right_drop_m',
    'xylophone glockenspiel': '左槌横坐标 left_x_m 右槌落距 right_drop_m',
    'vibraphone': '制音量 damper_fraction 转子转速 rotor_rpm',
    'tubular_bell bianzhong kalimba': '相对位置 span_fraction 握持位移 grip_travel_m',
}
EXAMPLES = {key: text.split() for group, text in CONTROLS.items() for key in group.split()}


def english(key):
    return NAMES.get(key, key.replace('_', ' ').capitalize())


def family_page(slug, items):
    zh, en, _ = FAMILIES[slug]
    lines = [f'# {zh} · {en}', '', '[项目首页](../../README.md)　[全部乐器](../README.md)　'
             f'[加载指南](../../docs/assets.md)　·　{len(items)} 件', '', '<table>']
    for start in range(0, len(items), 3):
        lines.append('<tr>')
        row = items[start:start + 3]
        for item in row:
            key, name = item['id'], item['name_zh']
            link = f'../{key}/README.md'
            lines.append(f'<td align="center" width="33%"><a href="{link}">'
                         f'<img src="../{key}/front.png" alt="{name}" width="320"><br>'
                         f'<strong>{name}</strong><br>{english(key)}</a></td>')
        if len(row) < 3:
            lines.append(f'<td colspan="{3 - len(row)}"></td>')
        lines.append('</tr>')
    return '\n'.join([*lines, '</table>', ''])


def views(key, name):
    main = [('front.png', '正面'), ('side.png', '侧面')]
    details = sorted((CAT / key).glob('detail-*.png'), key=lambda path: int(path.stem.split('-')[-1]))
    lines = ['<p align="center">']
    for image, caption in main:
        lines.append(f'<a href="{image}"><img src="{image}" width="48%" alt="{name} · {caption}"></a>')
    if details:
        lines.append('<br>')
        width = 48 if len(details) == 2 else min(62, 94 // len(details))
        for i, path in enumerate(details, start=1):
            lines.append(f'<a href="{path.name}"><img src="{path.name}" width="{width}%" '
                         f'alt="{name} · 局部特写 {i}"></a>')
    return '\n'.join([*lines, '</p>'])


def instrument_page(slug, item, roll, previous, following):
    key, name, family = item['id'], item['name_zh'], item['family']
    if family != FAMILIES[slug][0] or item['path'] != f'instruments/{key}/{key}.usdz':
        raise ValueError(f'Incorrect family or USDZ location for {key}')
    desc1, ch1, desc2, ch2 = EXAMPLES[key]
    if not {ch1, ch2}.issubset(item['controls']):
        raise ValueError(f'Control examples out of sync for {key}')
    shape = INPUTS[item['input_shape']]
    if roll:
        shape += '，另传滚转角'
    limit = item['limitation_zh'].split('留出 ')[0].rstrip('。') + '。'
    return f'''# {name} · {english(key)}

[← {family}](../families/{slug}.md)　[项目首页](../../README.md)　[单件规格](asset.json)

{views(key, name)}

[← {previous['name_zh']}](../{previous['id']}/README.md)　·　[{following['name_zh']} →](../{following['id']}/README.md)

**发声结构**　{item['mechanism_zh']}

- **声学求解**　`{item['engine']}` · `{item['driver']}` · 控制 {item['control_hz']:,} Hz · 音频 {item['audio_hz']:,} Hz
- **驱动输入**　{shape}
- **内部通道**　{desc1} `{ch1}` · {desc2} `{ch2}` · [全部 {len(item['controls'])} 项](asset.json)

## 独立加载与试奏

外置包 `../ResonantLab-Packs/instruments-72.zip` 中的文件为 `{item['path']}`。试奏另需同目录下的 `studio-72.zip`。

[安装依赖](../../docs/assets.md)后，在仓库根目录运行。解包和试奏请使用新目录。

```bash
python scripts/assets.py extract --id {key} --dest packs/{key}
python - <<'PY'
from pxr import Usd
stage = Usd.Stage.Open("packs/{key}/{item['path']}")
print(stage.GetDefaultPrim().GetPath())
PY
python scripts/studio.py play {key} --output runs/{key}
```

加载后根节点为 `/Instrument`。试奏生成 `runs/{key}/{key}-listen.wav`，[原始波形与静默对照](../../docs/assets.md#试奏与撤去激励)保存在同一目录。

**模型边界**　{limit}
'''


def pages():
    catalog = json.loads((CAT / 'instruments.json').read_text('utf-8'))['instruments']
    motions = json.loads((CAT / 'studio.lock.json').read_text('utf-8'))['motion']
    ids = {row['id'] for row in catalog}
    listed = [key for _, _, keys in FAMILIES.values() for key in keys.split()]
    if set(listed) != ids or len(listed) != len(ids) or set(EXAMPLES) != ids:
        raise ValueError('Each instrument must have one family and a control example')
    items = {row['id']: row for row in catalog}
    gallery = []
    for slug, (zh, en, keys) in FAMILIES.items():
        group = []
        for key in keys.split():
            folder = CAT / key
            item = json.loads((folder / 'asset.json').read_text('utf-8'))
            if item['id'] != key:
                raise ValueError(f'Incorrect card in {folder}')
            group.append(item)
            roll = item['group'] == 'Strings' and len(motions[key]) == 2
            i = len(gallery)
            following = listed[(i + 1) % len(listed)]
            yield folder / 'README.md', instrument_page(
                slug, item, roll, items[listed[i - 1]], items[following])
            gallery.append(dict(id=key, name=[item['name_zh'], english(key)],
                                family=[zh, en], arm=item['input']=='tool',
                                images=['front.png', 'side.png', *sorted(
                                    p.name for p in folder.glob('detail-*.png'))]))
        yield CAT / 'families' / (slug + '.md'), family_page(slug, group)

    data = json.dumps(gallery, ensure_ascii=False, separators=(',', ':'))
    yield CAT / 'gallery-data.js', '// Generated by tools/instrument_cards.py\nwindow.instrumentGallery = ' + data + ';\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Flag outdated files without writing files')
    args = parser.parse_args()
    output = dict(pages())
    for page, text in output.items():
        if args.check:
            if not page.exists() or page.read_text('utf-8') != text:
                raise SystemExit(f'Out of date: {page}')
        else:
            page.parent.mkdir(exist_ok=True)
            page.write_text(text, encoding='utf-8')
    print(f"{'Checked' if args.check else 'Wrote'} {len(output)} catalog files")

