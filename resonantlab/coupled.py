"""Versioned coupled-contact build for the frozen three-guitar kernel.

Keep the original benchmark bit-for-bit reproducible. The three local hooks
below add a temporary tip mass, compute free tip velocity and select the
implicit friction return. Neither the persistent state nor its ABI changes.
"""
import ctypes as ct
from functools import lru_cache
import hashlib,platform,subprocess,tempfile
from pathlib import Path
from . import continuum as cg

DIR=Path(__file__).resolve().parent
KINDS={'steel_guitar':[], 'classical_guitar':['-DRL_NYLON'], 'electric_guitar':['-DRL_SOLID']}
def source(footprint=0.,pad=False):
    frozen=(DIR/'continuum.c').read_bytes()
    if hashlib.sha256(frozen).hexdigest()!='905a696a962ee1ee73646b07c391c6911de3cbb5357945ed26488081a20c3bea':
        raise RuntimeError('Review contact hooks for the new continuum kernel')
    text=frozen.decode()
    for before,after in [
        ('int id,face;', 'double inverse_mass;int id,face;'),
        ('v->id=i;', 'v->inverse_mass=0.;v->id=i;'),
        ('p->vx=pick->v[0];p->vy=pick->v[1];p->vz=pick->v[2];','''
                /* Trial update on a copy only. The real tip below receives
                   both the actual contact impulse and the cantilever load. */
                Pick free_tip=*pick;
                double zero[3]={0},scratch[12]={0};
                pick_step(&free_tip,a,a+CTRL,(double)step/SUB,angles+it,zero,scratch);
                p->inverse_mass=1./pick->m;
                p->vx=free_tip.v[0];p->vy=free_tip.v[1];p->vz=free_tip.v[2];''')]:
        if text.count(before)!=1:raise RuntimeError('ambiguous C hook')
        text=text.replace(before,after)
    if footprint:
        if not .00003<=footprint<=.0014:raise ValueError('patch half width outside 30 to 1400 microns')
        pos=text.index('    int m=a->id;')
        text=text[:pos]+f"""    Tip local_tip=*a;
    a=&local_tip;
    const double micro_width={float(footprint):.16g};
"""+text[pos:]
        start=text.index('        double crossing=')
        end=text.index('        dr=-ridge',start)
        body='#include "footprint.h"\n'
        body=('        if(m>0){' if pad else '        if(m==0){')+'\n'+body+'        }else{\n'+text[start:end]+'        }\n'
        text=text[:start]+body+text[end:]
    i=text.index('    double nn=s->helix?')
    j=text.index('    double roll=(ft-dr*f)*dt',i)
    return text[:i]+'\n#include "contact_return.h"\n'+text[j:]

@lru_cache(None)
def native(kind,steps=40,probe=False,footprint=0.):
    if type(steps)!=int or steps not in (40,80,160,320,640,1280):
        raise ValueError('invalid solver substeps')
    if probe and kind!='steel_guitar':raise ValueError('blade instrumentation requires steel')
    flags=['-std=c99','-O3','-ffp-contract=fast','-shared','-fPIC',f'-DRL_STEPS={steps}',*KINDS[kind]]
    if probe:flags.append('-DRL_CAPTURE')
    src=source(footprint).encode()
    h=hashlib.sha256(str((flags,platform.platform(),platform.machine())).encode()+src)
    files=['contact_return.h','flexible_pick.h','peg.h']
    files+=['pickup.h','solid_body.h'] if kind=='electric_guitar' else ['spatial_body.h']
    if footprint:files.append('footprint.h')
    if probe:files.append('lab_sensors.h')
    for name in files:h.update((DIR/name).read_bytes())
    cache=Path.home()/'.cache'/'resonantlab'/'native'
    cache.mkdir(exist_ok=True,parents=True)
    path=cache/('joint_'+h.hexdigest()[:24]+'.so')
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            temp=Path(tmp)/'joint.so'
            subprocess.run(['cc',*flags,'-I',str(DIR),'-x','c','-','-lm','-o',str(temp)],check=True,input=src)
            temp.replace(path)
    lib=ct.CDLL(str(path))
    names=['guitar_bytes','guitar_init','guitar_helix','guitar_forces','guitar_texture','guitar_pick','guitar_run']
    if kind=='electric_guitar':names.append('guitar_circuit')
    ref=cg.library(kind)
    def bind(ref,names):
        for name in names:
            f,q=getattr(lib,name),getattr(ref,name)
            f.argtypes=q.argtypes;f.restype=q.restype
    bind(ref,names)
    if probe:
        from . import bench
        ref=bench.native(False,40)
        bind(ref,['lab_setup','lab_probe','lab_ir'])
    if ref.guitar_bytes()!=lib.guitar_bytes():raise RuntimeError('ABI mismatch')
    return lib

