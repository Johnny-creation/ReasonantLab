"""Offline instrument capture QC. Never opens an input device or a solver."""
from __future__ import annotations

from zipfile import BadZipFile
from struct import error as StructError
from fractions import Fraction
import math
from pathlib import Path
import re

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

from .protocol import (VERSION, HASH_PATTERN, ID_PATTERN, MOUNT_CHECKS, digest,
                       file_digest, read_json, verify, check_groups, _unique)


def _obj(**members):
    return dict(type='object',properties=members,additionalProperties=False,required=list(members))


def _options(*choices):
    return dict(type='string',enum=list(choices))


def _number(minimum=None,maximum=None):
    result = dict(type='number')
    if minimum is not None:
        result['minimum'] = minimum
    if maximum is not None:
        result['maximum'] = maximum
    return result


def _positive():
    return dict(type='number',exclusiveMinimum=0)


def _xyz():
    return dict(type='array',items=_number(),minItems=3,maxItems=3)


def _constant(value):
    return dict(type='string',const=value)


def _schema(**members):
    obj = _obj(**members)
    obj['$schema'] = 'https://json-schema.org/draft/2020-12/schema'
    return obj


_ID = dict(type='string',pattern=ID_PATTERN)
_HASH = dict(type='string',pattern=HASH_PATTERN)
_TEXT = dict(type='string',minLength=1)
_INDEX = dict(type='integer',minimum=0)
_FILE = _obj(path=_TEXT,sha256=_HASH)
_CHANNEL = _obj(delay_s=_number(),uncertainty_s=_number(0))
_CHECK = _obj(raw=_FILE,passed=dict(type='boolean'))
_READINGS = _obj(zero_mean_n=_number(),noise_rms_n=_number(0),reference_n=_positive(),
                 measured_n=_number(),sync_bound_s=_number(0))
_CHECKS = _obj(readings=_READINGS,**{name:_CHECK for name in MOUNT_CHECKS})
CALIBRATION_SCHEMA = _schema(
    version=_constant(VERSION),domain=_constant('physical'),mount_id=_ID,
    force_sensor_id=_ID,stage_id=_ID,force_scale_n_v=_positive(),force_limit_n=_positive(),
    force_uncertainty_n=_number(0),effective_bandwidth_hz=_positive(),anti_alias_hz=_positive(),
    contact_zero_mm=_number(),fixture_compliance_mm_n=_number(0),added_mass_g=_number(0),
    before=_CHECKS,after=_CHECKS)

RECORD_SCHEMA = _schema(
    version=_constant(VERSION),domain=_constant('physical'),source=_constant('instrument_capture'),
    freeze_sha256=_HASH,trial_id=_ID,attempt=dict(type='integer',minimum=1),source_track_id=_ID,
    outcome=_options('unreviewed','contact','miss','multiple','anomaly','interrupted'),
    notes=dict(type='string'),audio=_FILE,signals=_FILE,command=_FILE,calibration=_FILE,
    start_sample=_INDEX,stop_sample=dict(type='integer',minimum=1),channel=_INDEX,
    microphone_id=_ID,mic_position_m=_xyz(),pa_per_full_scale=_positive(),
    temperature_c=_number(),humidity_pct=_number(0,100),support=_TEXT,tool_id=_ID,
    setup_notes=_TEXT,release_witness=_options('none','high_speed_video','displacement_sensor'),
    clocks=_obj(audio=_CHANNEL,force=_CHANNEL,handle=_CHANNEL),
    **{'tip_clock':dict(anyOf=[_CHANNEL,dict(type='null')]),
       'guitar':dict(anyOf=[_obj(pick_exposure_mm=_positive(),string_age_days=_number(0),
                                 tuning_hz=dict(type='array',items=_positive(),minItems=6,maxItems=6)),
                            dict(type='null')])})


def validate(value,schema=RECORD_SCHEMA,location='record'):
    """Check the closed subset used by the two published JSON schemas."""
    if 'anyOf' in schema:
        for choice in schema['anyOf']:
            try:
                validate(value,choice,location)
                return
            except ValueError:
                pass
        raise ValueError(f'{location}: invalid optional object')
    kind = schema['type']
    allowed = dict(object=(dict,),array=(list,),string=(str,),number=(int,float),
                   integer=(int,),boolean=(bool,),null=(type(None),))
    if type(value) not in allowed[kind]:
        raise ValueError(f'{location}: expected {kind}')
    if kind=='object':
        if set(value)!=set(schema['required']):
            diff = sorted(set(value)^set(schema['required']))
            raise ValueError(f'{location}: missing or unexpected {diff}')
        for k,v in value.items():
            validate(v,schema['properties'][k],location+'.'+k)
    elif kind=='array':
        if not schema['minItems']<=len(value)<=schema['maxItems']:
            raise ValueError(f'{location}: unexpected vector size')
        for i,v in enumerate(value):
            validate(v,schema['items'],f'{location}[{i}]')
    elif kind=='string':
        if ('const' in schema and schema['const']!=value or
            'enum' in schema and value not in schema['enum'] or
            'pattern' in schema and not re.fullmatch(schema['pattern'],value) or
            len(value.strip())<schema.get('minLength',0)):
            raise ValueError(f'{location}: invalid string')
    elif kind in ('integer','number'):
        if (not math.isfinite(value) or value<schema.get('minimum',-math.inf)
                or value>schema.get('maximum',math.inf)
                or value<=schema.get('exclusiveMinimum',-math.inf)):
            raise ValueError(f'{location}: outside range')


def template(schema):
    """Missing facts remain null. A blank form is never an accepted recording."""
    if schema.get('type')=='object':
        return {name:template(sub) for name,sub in schema['properties'].items()}
    if schema.get('type')=='array':
        return [None]*schema['minItems']
    return schema.get('const')


def forms(lock,pin,trial):
    p = verify(lock,pin)
    if p['design']['domain']!='physical':
        raise ValueError('capture forms require a physical plan')
    rows = {r['trial_id']:r for r in p['rows']}
    if trial not in rows:
        raise ValueError('unknown trial')
    row = rows[trial]
    setup = p['setups'][row['setup_id']]
    r = template(RECORD_SCHEMA)
    r.update(freeze_sha256=pin,trial_id=trial,attempt=1,notes='',outcome='unreviewed',
             release_witness='none')
    if row['kind']=='steel_guitar':
        r['guitar'] = template(RECORD_SCHEMA['properties']['guitar']['anyOf'][0])
    c = template(CALIBRATION_SCHEMA)
    c['mount_id'] = setup['mount_id']
    return r,c


def _file(root,label):
    name = Path(label['path'])
    if name.is_absolute():
        raise ValueError('raw files must use paths relative to the dataset')
    full = (root/name).resolve(strict=True)
    if not full.is_relative_to(root) or not full.is_file():
        raise ValueError('file outside the dataset')
    if file_digest(full)!=label['sha256']:
        raise ValueError(f'file hash mismatch for {name}')
    return full


def _audio(path,channel):
    rate,x = wavfile.read(path)
    if x.ndim==1:
        x = x[:,None]
    if x.ndim!=2 or x.shape[1]<=channel or rate<=0:
        raise ValueError('invalid WAV channel or sample rate')
    x = x[:,channel]
    if x.dtype.kind=='f':
        full = 1.
        y = x.astype(float)
    elif x.dtype.kind in 'ui':
        gain = 2.**(8*x.dtype.itemsize-1)
        y = x.astype(float)/gain-int(x.dtype.kind=='u')
        full = 1.-1./gain
    else:
        raise ValueError('unsupported WAV format')
    if not np.isfinite(y).all():
        raise ValueError('nonfinite audio')
    return int(rate),y,full


def _array(data,key):
    if key not in data:
        raise ValueError(f'missing {key}')
    x = data[key]
    if x.dtype.kind not in 'fiu' or not np.isfinite(x).all():
        raise ValueError(f'nonfinite or nonnumeric {key}')
    return x


def _markers(data,key,n):
    x = _array(data,'marker_'+key+'_samples')
    if (x.dtype.kind not in 'iu' or x.ndim!=1 or len(x)<3 or
            np.any(x>=n) or np.any(x<0) or np.any(x[1:]<=x[:-1])):
        raise ValueError(f'{key} requires at least three ordered, valid marker indices')
    return x.astype(np.int64)


def _clock(data,name,markers,delay,interval):
    t = _array(data,name+'_time_s').astype(float)
    if t.ndim!=1 or len(t)<3 or np.min(np.diff(t))<=0:
        raise ValueError(f'invalid {name} timestamps')
    pick = _markers(data,name,len(t))
    if pick.shape!=markers.shape:
        raise ValueError('synchronization marker counts differ')
    # Fit local clock readings onto the original audio clock. Channel
    # latency is a separately characterized delay relative to its marker.
    x = t[pick]
    xc = x-x.mean()
    factor = float((xc@(markers-markers.mean()))/(xc@xc))
    offset = float(markers.mean()-factor*x.mean())
    residual = float(np.max(np.abs(xc*factor-(markers-markers.mean()))))
    corrected = (t-x.mean())*factor+markers.mean()-delay['delay_s']
    dt = np.diff(corrected)
    h = float(np.median(dt))
    if not np.all(np.isfinite(corrected)) or h<=0 or np.min(dt)<=0:
        raise ValueError(f'cannot resolve {name} clock')
    start,stop = interval
    i,j = np.searchsorted(corrected,[start,stop])
    if j-i<3 or corrected[0]>start+h or corrected[-1]<stop-1.5*h:
        raise ValueError(f'{name} does not span the audio window')
    span = dt[i:j-1]
    worst = float(np.max(span))
    bound = residual+delay['uncertainty_s']+.5*worst
    report = dict(scale=factor,offset_s=offset,drift_ppm=(factor-1)*1.e6,
                  max_marker_residual_s=residual,rate_hz=1/h,largest_step_s=worst,
                  missing_step_suspected=worst>1.5*h,bound_s=bound,
                  corrected_delay_s=delay['delay_s'],first_index=int(i),stop_index=int(j))
    return report,corrected,slice(i,j)


def _track(data,key,size,columns):
    v = _array(data,key).astype(float)
    if v.ndim==1:
        v = v[:,None]
    if v.ndim!=2 or len(v)!=size or v.shape[1] not in columns:
        raise ValueError(f'{key} shape mismatch')
    return v


def _signals(data,r,cal,rate,n,errors,warnings):
    clocks = r['clocks']
    delays = dict(clocks)
    if r['tip_clock'] is not None:
        delays['tip'] = r['tip_clock']
    indices = _markers(data,'audio',n)
    markers = indices/rate
    audio_delay = clocks['audio']['delay_s']
    interval = np.array([r['start_sample'],r['stop_sample']])/rate-audio_delay
    if markers[0]>interval[0] or markers[-1]<interval[1]-1/rate:
        errors.append('markers_do_not_bracket_window')
    reports = {}
    stats = {}
    for name in ('force','handle','tip'):
        if name not in delays:
            continue
        log,t,win = _clock(data,name,markers,delays[name],interval)
        reports[name] = log
        if log['missing_step_suspected']:
            errors.append(name+'_sample_gap')
        if name=='force':
            v = _track(data,'force_n',len(t),(1,3))[win]
            stats['peak_component_n'] = float(np.max(abs(v)))
            stats['force_rms_n'] = float(np.sqrt(np.mean(np.sum(v*v,axis=1))))
            if stats['peak_component_n']>=cal['force_limit_n']:
                errors.append('force_full_scale')
            if stats['peak_component_n']<=cal['force_uncertainty_n']:
                warnings.append('force_below_uncertainty')
            if log['rate_hz']<19999.5:
                warnings.append('force_below_pilot_rate')
            if not cal['effective_bandwidth_hz']<=cal['anti_alias_hz']<.5*log['rate_hz']:
                errors.append('force_bandwidth_or_antialias')
        elif name=='handle':
            v = _track(data,'handle_mm',len(t),(3,))[win]
            speed = np.linalg.norm(np.diff(v,axis=0),axis=1)/np.diff(t[win])
            stats['travel_mm'] = np.ptp(v,axis=0).tolist()
            stats['displacement_mm'] = (v[-1]-v[0]).tolist()
            stats['peak_speed_mm_s'] = float(np.max(speed))
            if stats['peak_speed_mm_s']==0:
                warnings.append('stationary_handle')
        else:
            for key in ('tip_mm','string_mm'):
                p = _track(data,key,len(t),(3,))[win]
                if np.all(p==p[0]):
                    warnings.append('stationary_'+key)
    # Conservative sum of marker error, residual sensor delay uncertainty
    # and half a sample period, using the worst observed sampling interval.
    audio_bound = clocks['audio']['uncertainty_s']+.5/rate
    bound = audio_bound+sum(log['bound_s'] for log in reports.values())
    if bound>.00025:
        warnings.append('uncertainty_over_0.25_ms')
    return dict(clocks=reports,uncertainty_s=bound,**stats)


def sample_id(r):
    """A microphone view of one attempt, distinct from trial and track IDs."""
    return digest([r[k] for k in ('version','domain','freeze_sha256','trial_id',
                                   'attempt','microphone_id')])


def assess(record,root,plan_row,setup,pin):
    """Assess one record. Call audit() for freeze pin and cross-track checks."""
    r = record
    root = Path(root).resolve(strict=True)
    validate(r)
    if r['freeze_sha256']!=pin or r['trial_id']!=plan_row['trial_id'] or plan_row['domain']!='physical':
        raise ValueError('sample identity or domain mismatch')
    guitar = plan_row['kind']=='steel_guitar'
    if (r['guitar'] is not None)!=guitar:
        raise ValueError('instrument setup mismatch')
    tip = r['release_witness']!='none'
    if tip!=(r['tip_clock'] is not None) or tip and not guitar:
        raise ValueError('release evidence requires an independent, synchronized tip and string')
    raw = {k:_file(root,r[k]) for k in ('audio','signals','calibration','command')}
    cal = read_json(raw['calibration'])
    validate(cal,CALIBRATION_SCHEMA,'calibration')
    if setup['mount_id']!=cal['mount_id']:
        raise ValueError('wrong mount calibration')
    errors,warnings = [],[]
    evidence = set()
    for phase in ('before','after'):
        for name in MOUNT_CHECKS:
            check = cal[phase][name]
            _file(root,check['raw'])
            evidence.add(check['raw']['sha256'])
            if not check['passed']:
                errors.append(phase+'_'+name+'_failed')
    if len(evidence)<2:
        errors.append('pre_post_evidence_indistinguishable')
    readings = [cal[phase]['readings'] for phase in ('before','after')]
    zero_drift = abs(readings[0]['zero_mean_n']-readings[1]['zero_mean_n'])
    load_error = max(abs(v['measured_n']-v['reference_n']) for v in readings)
    noise = max(v['noise_rms_n'] for v in readings)
    for key,v in (('zero_drift',zero_drift),('load_error',load_error),('noise',noise)):
        if v>cal['force_uncertainty_n']:
            warnings.append(key+'_exceeds_declared_uncertainty')
    rate,x,full = _audio(raw['audio'],r['channel'])
    if not 0<=r['start_sample']<r['stop_sample']<=len(x):
        raise ValueError('invalid original-track window')
    clip = x[r['start_sample']:r['stop_sample']]
    if rate<96000:
        warnings.append('audio_below_recommended_96khz')
    if rate<48000:
        errors.append('insufficient_audio_bandwidth_for_48k_copy')
    if np.min(clip)<=-1. or np.max(clip)>=full:
        errors.append('audio_full_scale')
    if not np.ptp(clip):
        errors.append('flat_audio_channel')
    with np.load(raw['signals'],allow_pickle=False) as data:
        stats = _signals(data,r,cal,rate,len(x),errors,warnings)
    stats.update(zero_drift_n=zero_drift,max_load_error_n=load_error,noise_rms_n=noise)
    stats['uncertainty_s'] = max(stats['uncertainty_s'],*(v['sync_bound_s'] for v in readings))
    if stats['uncertainty_s']>.00025 and 'uncertainty_over_0.25_ms' not in warnings:
        warnings.append('uncertainty_over_0.25_ms')
    if r['outcome'] in ('unreviewed','anomaly','interrupted'):
        warnings.append('outcome_requires_review')
    if plan_row['batch']=='D':
        expected_sign = -1 if plan_row['direction']=='down' else 1
        if stats['displacement_mm'][1]*expected_sign<=0:
            warnings.append('sweep_direction_requires_review')
    # QC is a technical screen. It cannot assert origin, actual contact,
    # perceptual equivalence or pass a physical acceptance criterion.
    return dict(sample_id=sample_id(r),record_sha256=digest(r),trial_id=r['trial_id'],
                repeat_group=plan_row['repeat_group'],batch=plan_row['batch'],
                split=plan_row['split'],domain='declared_physical',outcome=r['outcome'],
                audio_hz=rate,raw_audio_peak_fs=float(np.max(abs(clip))),
                rms_pa=float(np.sqrt(np.mean(clip**2))*r['pa_per_full_scale']),
                errors=errors,warnings=warnings,technical_qc=not errors,
                millisecond_timing=not errors and stats['uncertainty_s']<=.00025,
                release_review_possible=not errors and tip and stats['uncertainty_s']<=.00025
                and 'stationary_tip_mm' not in warnings and 'stationary_string_mm' not in warnings
                and r['outcome'] in ('contact','multiple'),**stats)


def _assert_record_groups(items):
    group,logs,ids,segments = {},{},set(),{}
    takes,timeline = {},{}
    for r,row,setup in items:
        name = sample_id(r)
        if name in ids:
            raise ValueError('duplicate sample identity')
        ids.add(name)
        slot = row['trial_id'],r['attempt']
        mount = setup['mount_id']
        track = r['source_track_id']
        _unique(takes,slot,(track,r['signals']['sha256'],r['command']['sha256'],r['outcome']))
        _unique(logs,mount,r['calibration']['sha256'])
        for label,value in [('track',track),('audio',r['audio']['sha256']),
                            ('signals',r['signals']['sha256'])]:
            _unique(group,(label,value),(mount,row['split']))
        # A multi-channel recording may supply several microphone views.
        # It does not supply independent trials or repeated attempts.
        channel = (r['audio']['sha256'],r['channel'])
        _unique(group,('view',*channel),r['microphone_id'])
        segment = r['start_sample'],r['stop_sample']
        _unique(segments,(*channel,*segment),slot)
        if row['batch']=='D':
            run = row['campaign'],r['attempt']
            _unique(logs,('sweep',*run),track)
            _unique(logs,('sweep_file',*run,r['microphone_id']),channel)
            timeline.setdefault((*run,r['microphone_id']),[]).append((row['order'],*segment))
    for spans in timeline.values():
        spans.sort()
        if any(b[1]<a[2] for a,b in zip(spans,spans[1:])):
            raise ValueError('overlapping or reordered continuous sweep windows')


def audit(locks,records,root):
    """Audit physical records for one or more jointly evaluated campaigns.

    locks is an iterable of (freeze, independent_pin) pairs. records is a
    sequence of metadata dictionaries. Invalid records stay in the report.
    A grouping conflict invalidates the cohort, not only its last row.
    """
    plans = {}
    for lock,pin in locks:
        if pin in plans:
            raise ValueError('duplicate freeze')
        plans[pin] = verify(lock,pin)
    if not plans:
        raise ValueError('missing freeze')
    check_groups(list(plans.values()))
    lookup = {(pin,r['trial_id']):(r,p['setups'][r['setup_id']])
              for pin,p in plans.items() for r in p['rows']}
    items,results = [],[]
    for index,r in enumerate(records,1):
        try:
            validate(r)
            key = (r['freeze_sha256'],r['trial_id'])
            if key not in lookup:
                raise ValueError('trial is not registered in these physical freezes')
            row,setup = lookup[key]
            items.append((r,row,setup))
            result = assess(r,root,row,setup,key[0])
        except (ValueError,OSError,TypeError,IndexError,OverflowError,EOFError,
                BadZipFile,StructError) as exc:
            result = dict(trial_id=r.get('trial_id') if isinstance(r,dict) else None,
                          technical_qc=False,millisecond_timing=False,release_review_possible=False,
                          errors=[str(exc)],warnings=[])
        result['input_number'] = index
        results.append(result)
    conflicts = []
    try:
        _assert_record_groups(items)
    except ValueError as exc:
        conflicts.append(str(exc))
    submitted = {row['trial_id'] for _,row,_ in items}
    clean = {r['trial_id'] for r in results if r['technical_qc']}
    missing = [tid for _,tid in lookup if tid not in submitted]
    caveats = []
    for kind in sorted({r['kind'] for r,_ in lookup.values()}):
        group = [(r,s) for r,s in lookup.values() if r['kind']==kind]
        instruments = {s['instrument_id'] for _,s in group}
        people = {s['performer_id'] for _,s in group}
        pairs = {(s['instrument_id'],s['performer_id']) for _,s in group}
        if len(instruments)==1:
            caveats.append(kind+':single_instrument_only')
        if len(pairs)==len(instruments)==len(people)>1:
            caveats.append(kind+':instrument_and_performer_jointly_changed')
        if not any(r['split']=='sealed' for r,_ in group):
            caveats.append(kind+':no_sealed_group')
    return dict(version=VERSION,domain='declared_physical',pins=sorted(plans),scope_limits=caveats,
                submitted_views=len(results),submitted_trials=len(submitted),planned=len(lookup),
                technical_clean_trials=len(clean),invalid_views=sum(not r['technical_qc'] for r in results),
                conflicts=conflicts,missing_trials=missing,records=results,
                group_integrity=not conflicts,physical_acceptance='not_assessed',
                complete_technical_screen=bool(results) and not conflicts and not missing and
                all(r['technical_qc'] for r in results))


def evaluation_copy(record,root,output):
    """Write a scale-preserving derivative without touching the original."""
    validate(record)
    path = _file(Path(root).resolve(strict=True),record['audio'])
    fs,x,_ = _audio(path,record['channel'])
    i,j = record['start_sample'],record['stop_sample']
    if fs<48000 or not 0<=i<j<=len(x):
        raise ValueError('unsupported original rate or window')
    ratio = Fraction(48000,fs)
    # Convert the complete track before cutting to avoid artificial transients
    # at the edges of adjacent D windows.
    y = resample_poly(x,ratio.numerator,ratio.denominator)
    a,b = math.ceil(i*ratio),math.ceil(j*ratio)
    if b==a:
        raise ValueError('window shorter than one evaluation sample')
    with Path(output).open('xb') as f:
        wavfile.write(f,48000,y[a:b].astype(np.float32))
    return dict(role='evaluation_copy',original_audio_sha256=record['audio']['sha256'],
                sample_id=sample_id(record),sha256=file_digest(output),sample_rate=48000,
                samples=b-a,channel=record['channel'],gain=1.,source_rate=fs,
                original_start=i,original_stop=j,time_origin_s=a/48000.)
