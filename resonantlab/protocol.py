"""Pre-registered acquisition plans and physical-recording provenance.

This module defines trial slots, never actuator coordinates or expected results.
No audio, solver or hardware is touched by the planning functions.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

VERSION = 'resonantlab.protocol/1'
DEFAULT_SEED = 1729
SPLITS = ('pilot', 'development', 'validation', 'sealed')
AXES = ('action', 'remount', 'date', 'instrument', 'performer')
MOUNT_CHECKS = ('quiet', 'empty_stroke', 'known_load', 'fixture_step', 'clock_sync')
CONDITIONS = ('string', 'other_string', 'depth', 'position', 'pick', 'muted',
              'direction', 'speed', 'angle', 'side', 'point')
ID_PATTERN = r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$'
HASH_PATTERN = r'^[a-f0-9]{64}$'


def canonical(obj):
    """Strict, deterministic serialization independent of dict insertion order."""
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),
                      allow_nan=False).encode('utf-8')


def digest(obj):
    return sha256(canonical(obj)).hexdigest()


def file_digest(path):
    h = sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda:f.read(1<<20),b''):
            h.update(data)
    return h.hexdigest()


def read_json(path):
    def unique(fields):
        result = {}
        for k,v in fields:
            if k in result:
                raise ValueError(f'duplicate key {k}')
            result[k] = v
        return result
    data = json.loads(Path(path).read_text(encoding='utf-8'),object_pairs_hook=unique)
    canonical(data)
    return data


def _identifier(x):
    if not isinstance(x,str) or not re.fullmatch(ID_PATTERN,x):
        raise ValueError('expected a nonempty pseudonymous identifier')
    return x


def manifest(domain='simulation',seed=DEFAULT_SEED,*,campaign='round-01',
             protocol='v1',pilot_protocol=None):
    """Generate immutable trial identities in randomized execution order.

    In the unchanged design the first 108 trials (A) are also part of C.
    A revised protocol requires 108 additional C recordings. Pilot B stays
    distinct, irrespective of the revised protocol. D is one continuous run.
    """
    if domain not in ('simulation','physical') or type(seed) is not int:
        raise ValueError('domain must be simulation or physical, seed an integer')
    _identifier(campaign)
    _identifier(protocol)
    pilot_protocol = protocol if pilot_protocol is None else _identifier(pilot_protocol)
    reuse = pilot_protocol==protocol
    chunks = {k:[] for k in ('A','B','C','down','up','E')}

    def add(block,batch,number,**values):
        pilot = block in ('A','B')
        revision = pilot_protocol if pilot else protocol
        kind = 'triangle' if batch=='E' else 'steel_guitar'
        fields = {key:values.get(key) for key in CONDITIONS}
        action = dict(kind=kind,**fields)
        # For the open-string cross test, the played gesture is the same
        # as in a single-string trial even if the other string is observed.
        if batch in ('A','B','C'):
            action.pop('other_string')
            action.pop('muted')
        action_id = digest(action)[:24]
        condition_id = digest([kind,batch,fields])[:24]
        group = digest([VERSION,domain,campaign,revision,condition_id])[:24]
        for n in range(1,number+1):
            trial = f'{domain[:3]}-{group}-{n:02}'
            chunks[block].append(dict(trial_id=trial,condition_id=condition_id,repeat=n,
                order=0,kind=kind,batch=batch,pilot=pilot,domain=domain,
                split=('pilot' if pilot else 'development') if domain=='physical' else 'benchmark',
                block='D' if batch=='D' else block,action_id=action_id,repeat_group=group,
                campaign=campaign,protocol=revision,**fields))

    for string,depth,position,pick in product(range(6),range(3),(.12,.22,.35),range(2)):
        values = dict(string=string,depth=depth,position=position,pick=pick)
        if string in (0,4):
            add('A','C' if reuse else 'A',3,**values)
        if string not in (0,4) or not reuse:
            add('C','C',3,**values)
    for string,muted,depth in product((0,4),(False,True),range(3)):
        add('B','B',5,string=string,other_string=4-string,depth=depth,position=.22,
            pick=0,muted=muted)
    for direction,speed,angle,depth in product(('down','up'),range(3),range(2),(1,2)):
        add(direction,'D',5,direction=direction,speed=speed,angle=angle,depth=depth,
            position=.22,pick=0)
    for side,point,speed,muted in product(range(3),range(2),range(3),(False,True)):
        add('E','E',3,side=side,point=point,speed=speed,muted=muted)

    # SHA sorting also reproduces the order across Python versions.
    for chunk in chunks.values():
        chunk.sort(key=lambda row:digest([seed,row['trial_id']]))
    sweep = [r for pair in zip(chunks['down'],chunks['up'],strict=True) for r in pair]
    rows = chunks['A']+chunks['B']+chunks['C']+sweep+chunks['E']
    for n,r in enumerate(rows,1):
        r['order'] = n
    return rows

# Each pin covers an external artifact. The freeze stores the files' hashes,
# not local absolute paths, so the record remains portable.
PINS = ('commands','code','parameters','metrics','exclusions','thresholds','calibration_budget')
SETUP = ('instrument_id','performer_id','mount_id','session_id','date')


def plan(domain='physical',seed=DEFAULT_SEED,*,campaign='round-01',protocol='v1',
         pilot_protocol=None):
    """A plan is unfilled. It contains neither observations nor validation claims."""
    design = dict(domain=domain,seed=seed,campaign=campaign,protocol=protocol,
                  pilot_protocol=protocol if pilot_protocol is None else pilot_protocol)
    rows = manifest(**design)
    if domain=='physical':
        for row in rows:
            row['setup_id'] = None
    return dict(version=VERSION,design=design,rows=rows,setups={},holdout_axes=[],
                registration=dict.fromkeys(PINS))


def _exact(record,fields,where):
    if not isinstance(record,dict) or set(record)!=set(fields):
        raise ValueError(f'{where} requires exactly {sorted(fields)}')


def _unique(group,key,value):
    if group.setdefault(key,value)!=value:
        raise ValueError(f'conflicting assignment for {key}')


def counts(p):
    rows = p['rows']
    return dict(domain=p['design']['domain'],planned=len(rows),
                by_batch=dict(Counter(r['batch'] for r in rows)),
                by_block=dict(Counter(r['block'] for r in rows)),
                by_split=dict(Counter(r['split'] for r in rows)),
                pilot=sum(r['pilot'] for r in rows),
                manifest_sha256=digest(rows))


def check_groups(plans):
    """Keep repeated measures and setup identities in one split.

    AXES are pre-registered claims and are checked between training and
    each holdout, as well as between validation and sealed data. No claim
    of a single changed factor is inferred from these checks.
    """
    plans = list(plans)
    memberships,mounts,serials,identity = {},{},set(),{}
    axes = set().union(*(set(p['holdout_axes']) for p in plans))
    for p in plans:
        if p['design']['domain']!='physical':
            raise ValueError('physical grouping rejects simulation plans')
        if not set(p['holdout_axes'])<=set(AXES):
            raise ValueError('unknown holdout axis')
        continuous = set()
        for r in p['rows']:
            trial = r['trial_id']
            if trial in serials:
                raise ValueError(f'duplicate trial {trial}')
            serials.add(trial)
            split = r['split']
            if split not in SPLITS or (split=='pilot')!=r['pilot']:
                raise ValueError(f'pilot data cannot change role at {trial}')
            setup = p['setups'][_identifier(r['setup_id'])]
            _exact(setup,SETUP,'setup')
            for v in setup.values():
                _identifier(v)
            if date.fromisoformat(setup['date']).isoformat()!=setup['date']:
                raise ValueError('expected YYYY-MM-DD')
            mount = setup['mount_id']
            _unique(mounts,('mount',mount),(split,r['kind'],setup['instrument_id'],setup['date']))
            _unique(memberships,('repeat',r['repeat_group']),split)
            _unique(identity,('instrument',setup['instrument_id']),r['kind'])
            _unique(identity,('session',setup['session_id']),setup['date'])
            _unique(identity,('mount_session',mount),setup['session_id'])
            if r['batch']=='D':
                continuous.add((r['setup_id'],split))
            values = dict(action=r['action_id'],remount=mount,date=setup['date'],
                          instrument=setup['instrument_id'],performer=setup['performer_id'])
            group = 'training' if split in ('pilot','development') else split
            for axis in axes:
                _unique(memberships,(r['kind'],axis,values[axis]),group)
        if p['holdout_axes'] and not any(r['split'] in ('validation','sealed') for r in p['rows']):
            raise ValueError('holdout claim requires a holdout group')
        if len(continuous)>1:
            raise ValueError('D requires one continuous setup and split')
    return True


def _validate_plan(p):
    _exact(p,('version','design','rows','setups','holdout_axes','registration'),'plan')
    if p['version']!=VERSION:
        raise ValueError('protocol version')
    _exact(p['design'],('domain','seed','campaign','protocol','pilot_protocol'),'design')
    originals = manifest(**p['design'])
    _exact(p['registration'],PINS,'registration')
    for k,v in p['registration'].items():
        if not isinstance(v,str) or not re.fullmatch(HASH_PATTERN,v):
            raise ValueError(f'missing SHA-256 for {k}')
    if not isinstance(p['holdout_axes'],list) or not isinstance(p['setups'],dict):
        raise ValueError('invalid assignment structure')
    if p['design']['domain']=='simulation':
        if p['setups'] or p['holdout_axes'] or digest(p['rows'])!=digest(originals):
            raise ValueError('simulation plans must remain benchmarks')
        return
    for r,base in zip(p['rows'],originals,strict=True):
        if not isinstance(r,dict) or 'split' not in r or 'setup_id' not in r:
            raise ValueError('physical trial missing assignment')
        base.update(split=r['split'],setup_id=_identifier(r['setup_id']))
        if canonical(r)!=canonical(base):
            raise ValueError(f'altered design at {base["trial_id"]}')
    if set(p['setups'])!={r['setup_id'] for r in p['rows']}:
        raise ValueError('unknown or unused setup')
    check_groups([p])


def freeze(p):
    """Return an independent snapshot. Store its pin separately before acquisition."""
    data = json.loads(canonical(p))
    _validate_plan(data)
    return dict(plan=data,sha256=digest(data))


def verify(lock,pin):
    _exact(lock,('plan','sha256'),'freeze')
    if digest(lock['plan'])!=pin or lock['sha256']!=pin:
        raise ValueError('freeze differs from the separately supplied pin')
    _validate_plan(lock['plan'])
    return lock['plan']


def mount_checklist(p):
    """Ten separate calibration records per physical mounting, outside N."""
    if p['design']['domain']!='physical':
        raise ValueError('no physical calibration for simulated trials')
    mounts = sorted({s['mount_id'] for s in p['setups'].values()})
    return [dict(mount_id=m,phase=phase,check=check)
            for m in mounts for phase in ('before','after') for check in MOUNT_CHECKS]
