"""Reconstruct joints from link transforms. Run via scripts/octet.py motion."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
sys.path.insert(0, str(HERE))
from chain import Chain, summary

def read(p):
    return json.loads(p.read_text())

TASK = read(HERE / 'reach.json')
TOL = TASK['tolerance']
FPS = TASK['fps']
SIDES = ('left', 'right')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def norm(x):
    return np.linalg.norm(x, axis=-1)


def degrees(A):
    return np.rad2deg(Rotation.from_matrix(A).magnitude())


def wrist_error(x, rot, ref):
    return dict(position_mm=summary(1000 * norm(x - ref[:, :3, 3])),
                orientation_deg=summary(degrees(rot @ ref[:, :3, :3].swapaxes(-1, -2))))


def peak(x, names, delta=0):
    t, i = np.unravel_index(np.argmax(x), x.shape)
    return dict(max=float(x[t, i]), frame=int(t + delta), joint=names[i])


def exceed(x, names, tol, delta=0):
    """Positive excess per frame x DOF. Speed records name the later frame."""
    bad = x > tol
    counts = bad.sum(axis=0)
    return dict(tolerance=tol, samples=int(bad.sum()), frames=int(np.count_nonzero(bad.any(axis=1))),
                strict_positive_samples=int((x > 0).sum()),
                peak=peak(x, names, delta) if x.max() > 0 else None,
                per_joint_samples={n: int(c) for n, c in zip(names, counts) if c})


def limits(q, model, names, readback):
    cols = [model.idx[n] for n in names]
    lo, hi, vmax = model.lo[cols], model.hi[cols], model.speed[cols]
    excess = np.maximum(q - hi, lo - q)
    speed = np.abs(np.diff(q, axis=0)) * FPS
    tol_deg = TOL['observed_angle_deg'] if readback else np.rad2deg(TOL['command_angle_rad'])
    tol_speed = TOL[('observed' if readback else 'command') + '_velocity_rad_s']
    out = dict(angle_excess_deg=exceed(np.rad2deg(excess), names, tol_deg))
    if len(speed):
        out.update(speed_excess_rad_s=exceed(speed - vmax, names, tol_speed, 1),
                   speed_rad_s=peak(speed, names, 1), speed_fraction=peak(speed / vmax, names, 1))
    else:
        out['speed_excess_rad_s'] = None
    return out


def relative_joints(p, r, joints):
    """Child world frame relative to parent @ URDF origin = rotation around axis."""
    q, deg, mm = [], [], []
    for name, j in joints.items():
        a, b = j['parent'], j['child']
        m, u = np.asarray(j['frame']), np.asarray(j['axis'])
        require(abs(norm(u) - 1.) < 1e-7, name + ': non-unit axis')
        origin = p[a] + r[a] @ m[:3, 3]
        rr = (r[a] @ m[:3, :3]).swapaxes(1, 2) @ r[b]
        # Signed twist from quaternion projection, selecting the branch (-pi,pi].
        h = Rotation.from_matrix(rr).as_quat()
        theta = 2 * np.arctan2(h[:, :3] @ u, h[:, 3])
        theta = np.arctan2(np.sin(theta), np.cos(theta))
        fitted = Rotation.from_rotvec(theta[:, None] * u).as_matrix()
        q.append(theta)
        deg.append(degrees(rr @ fitted.swapaxes(-1, -2)))
        mm.append(1000 * norm(p[b] - origin))
    return np.column_stack(q), np.column_stack(deg), np.column_stack(mm)


def contacts(doc, meta):
    hits = doc['contact_records']
    extrema = doc['worst_contact_m_frame']
    require(set(hits) == set(extrema), 'missing contact extrema')
    vals = []
    for pair, (sep, t) in extrema.items():
        require(np.isfinite(sep) and 0 <= t < doc['frames'], 'invalid contact')
        vals.append((1000. * sep, t, pair))
    best = min(vals) if vals else None
    return dict(enabled=doc['self_collision'], filtered_pairs=len(meta['filtered_pairs']),
                event_headers=sum(hits.values()), pairs=len(hits),
                negative_pairs=sum(v[0] < 0 for v in vals),
                min_mm=best[0] if best else None, frame=best[1] if best else None,
                pair=best[2] if best else None)


def verify(path, inputs=BASE):
    seat = path.stem
    model = Chain(seat)
    rig = read(BASE / 'rigs' / 'octet' / (seat + '.json'))
    require(rig['robot'] == model.kind and rig['fps'] == model.fps, 'incompatible archived rig')
    model.root = np.asarray(rig['root_world'])
    doc = read(path)
    meta_path = inputs / 'scenes' / (seat + '.json')
    meta = read(meta_path)
    n = doc['frames']
    require(seat == doc['seat'] == meta['seat'], f'{seat}: inconsistent seat names')
    require(model.fps == FPS and 0 < n <= TASK['frames'], f'{seat}: bad clock')
    steps = (n - 1) * doc['rate'] // FPS + round(doc['hold_s'] * doc['rate'])
    require(doc['rate'] % FPS == 0 and doc['steps'] == steps, f'{seat}: step count')
    target = inputs / TASK['observation']['command'].format(seat=seat)
    ref = target
    hashes = {}
    for kind, src in [('target', target), ('scene', meta_path.with_suffix('.usdc')), ('urdf', model.path)]:
        k = kind + '_sha256'
        hashes[k] = sha(src)
        require(hashes[k] == doc[k] == meta[k], f'{seat}: {kind} changed since drive')
    readback = path.with_suffix('.npz')
    hashes.update(observed_sha256=sha(ref), poses_sha256=sha(readback), metadata_sha256=sha(meta_path),
                  event_log_sha256=sha(path))
    with np.load(readback, allow_pickle=False) as run, np.load(target, allow_pickle=False) as act:
        links = run['links'].tolist()
        names = run['names'].tolist()
        x = run['poses'].astype(float)
        command = act['q'][:n].copy()
        require(int(act['rate']) == FPS and act['names'].tolist() == model.names, 'command order')
    require(names == list(meta['joints']) and links == list(meta['links']), 'readback order')
    require(len(names) == doc['dof'] and x.shape == (n, len(links), 7), 'readback shape')
    require(np.isfinite(x).all() and np.isfinite(command).all(), 'invalid readback/command')
    require(np.abs(norm(x[:, :, 3:]) - 1.).max() < 1e-4, 'quaternion norm')
    cols = [model.idx[k] for k in names]
    require(cols == [v['column'] for v in meta['joints'].values()], 'command columns')
    require(model.lo[cols].min() > -np.pi and model.hi[cols].max() < np.pi, 'angle branch')
    if doc['rest']:
        command[:] = command[0]
    p = {k: x[:, i, :3] for i, k in enumerate(links)}
    r = {k: Rotation.from_quat(x[:, i, 3:]).as_matrix() for i, k in enumerate(links)}
    q, axis, anchor = relative_joints(p, r, meta['joints'])
    fk = model.forward(command, subset={k for k in names if 'waist' in k or
                       any(part in k for part in ('shoulder', 'elbow', 'wrist'))})
    wrists = {}
    with np.load(ref, allow_pickle=False) as observed:
        for side in SIDES:
            k = side + '_' + TASK['observation']['wrist']
            v = model.forward(observed['unbiased'][:n],subset={k0 for k0 in names if 'waist' in k0 or any(part in k0 for part in ('shoulder', 'elbow', 'wrist'))})[k]
            require(v.shape == (n, 4, 4) and np.isfinite(v).all(), 'observed shape')
            wrists[side] = dict(vs_observed=wrist_error(p[k], r[k], v),
                                vs_command_fk=wrist_error(p[k], r[k], fk[k]),
                                command_fk_vs_observed=wrist_error(fk[k][:, :3, 3], fk[k][:, :3, :3], v))
    try:
        run_name = str(path.parent.relative_to(BASE))
    except ValueError:
        run_name = str(path.parent)
    out = dict(run=run_name, seat=seat, robot=model.kind, frames=n, dof=len(names),
               hashes=hashes, rate=doc['rate'], steps=doc['steps'], hold_s=doc['hold_s'],
               gravity=doc['gravity'], rest=doc['rest'], full_song=n == TASK['frames'] and not doc['rest'],
               anchor_mm=peak(anchor, names), axis_deg=peak(axis, names),
               anchor_bad_samples=int((anchor > TOL['anchor_mm']).sum()),
               axis_bad_samples=int((axis > TOL['axis_deg']).sum()),
               measured=limits(q, model, names, True),
               command=limits(command[:, cols], model, names, False),
               wrists=wrists, contact=contacts(doc, meta))
    return out


def combine(rows):
    def sum_limits(group, metric):
        return sum((row[group][metric] or {}).get('samples', 0) for row in rows.values())
    mins = [z for z in rows.values() if z['contact']['min_mm'] is not None]
    worst = min(mins, key=lambda z: z['contact']['min_mm']) if mins else None
    return dict(full_ensemble=set(rows) == set(TASK['seats']) and all(z['full_song'] for z in rows.values()),
                all_self_collision=all(z['contact']['enabled'] for z in rows.values()),
                joint_samples=sum(z['dof'] * z['frames'] for z in rows.values()),
                command_angle_samples=sum_limits('command', 'angle_excess_deg'),
                command_speed_samples=sum_limits('command', 'speed_excess_rad_s'),
                measured_angle_samples=sum_limits('measured', 'angle_excess_deg'),
                measured_speed_samples=sum_limits('measured', 'speed_excess_rad_s'),
                max_axis_deg=max(z['axis_deg']['max'] for z in rows.values()),
                max_anchor_mm=max(z['anchor_mm']['max'] for z in rows.values()),
                min_contact=dict(seat=worst['seat'], **worst['contact']) if worst else None)


def table(bundle):
    rows, overall = bundle['seats'], bundle['summary']
    tables = []
    for k, z in rows.items():
        name = TASK['seats'][k]
        def counts(g):
            a = z[g]['angle_excess_deg']['samples']
            b = z[g]['speed_excess_rad_s']
            return f"{a} / {b['samples'] if b else '—'}"
        c = z['contact']
        sep = ('无记录' if c['min_mm'] is None else f"{c['min_mm']:+.3f} @ {c['frame']}")
        if not c['enabled']:
            sep = '已关闭'
        def pair(side, key):
            t = z['wrists'][side][key]['position_mm']
            return f"{t['p95']:.2f} / {t['max']:.2f}"
        m = z['measured']['angle_excess_deg']['peak']
        tables.append((
            f"| {name} | {z['frames']} | {z['dof']} | {z['axis_deg']['max']:.6f} | "
            f"{z['anchor_mm']['max']:.6f} | {counts('command')} | {counts('measured')} | "
            f"{(m['max'] if m else 0):.5f} | {sep} |",
            f"| {name} | " + ' | '.join(pair(s, k) for k in ('vs_observed', 'vs_command_fk')
                                      for s in SIDES) + ' |'
        ))
    lines = [
        '# 《卡农》双腕轨迹与关节回读', '',
        '各席独立运行，固定骨盆，机器人在重力下运动，另用实际运动驱动乐器声学模型。由刚体世界位姿反解实际关节角，按相邻采样差计算速度。'
        '每秒回读 48 次，物理步进频率为 ' + '、'.join(map(str, sorted({v['rate'] for v in rows.values()}))) +
        ' Hz。速度统计无法排除采样间的瞬时超限。', '',
        f"共 {len(rows)} 席，{overall['joint_samples']:,} 个驱动关节采样。"
        f"指令角度超限 {overall['command_angle_samples']:,} 次、速度超限 {overall['command_speed_samples']:,} 次。"
        f"回读角度超限 {overall['measured_angle_samples']:,} 次、速度超限 {overall['measured_speed_samples']:,} 次。", '',
        '## 关节与自碰', '',
        '| 席位 | 帧数 | 驱动数 | 最大轴残差 ° | 最大锚点误差 mm | 指令角 / 速超限 | 回读角 / 速超限 | 最大超角 ° | 最小分离 mm @ 帧 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|',
        *[a for a, b in tables], '',
        '角度按关节帧计，速度按关节区间计。回读数值容差为 0.01° 和 0.01 rad/s，指令为 10⁻⁷ rad 和 10⁻⁷ rad/s。'
        '最大超角按未扣容差的正偏差列出。轴残差为相对转动拟合到规定转轴后的剩余旋转，锚点误差为关节两侧原点之间的距离。', '',
        '最小分离来自物理子步的自碰事件，负值表示碰撞代理重叠，正值表示进入接触带。'
        '未报告事件时无法给出最小间距。第 0 帧包含启动保持期。邻近连杆按场景清单过滤，碰撞代理与外观网格有差异。', '',
        '## 腕部位置误差', '',
        '各格为第 95 百分位 / 最大值，单位 mm。按帧号对齐，分别对照预定目标和限位后关节指令的正运动学结果。', '',
        '| 席位 | 预定左腕 | 预定右腕 | 指令左腕 | 指令右腕 |',
        '|---|---:|---:|---:|---:|',
        *[b for a, b in tables], '',
        '腕位误差不衡量指尖接触、演奏音准或音画同步。姿态误差、对应关节、有效过滤对数量、最大值帧号与输入哈希见同名 JSON。', ''
    ]
    return '\n'.join(lines)


