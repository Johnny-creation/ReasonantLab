"""Independent action-driven bowed and plucked string instruments."""
from importlib import import_module

RATE,FS=2400,48000
ARCH=('viola','double_bass')
HU=('zhonghu','gaohu','banhu')
PLUCK=('guqin','harp')
KINDS=ARCH+HU+PLUCK

def _impl(kind):
    if kind not in KINDS:raise ValueError(kind)
    family='arch' if kind in ARCH else 'hu' if kind in HU else 'pluck'
    return import_module('.strings7_'+family,__package__)

def controls(kind):return _impl(kind).controls(kind)
def create(kind,**kw):return _impl(kind).create(kind,**kw)
def panel(kind):return _impl(kind).panel(kind)
def motion(kind,params,duration=1.2):return _impl(kind).motion(kind,params,duration)
def example(kind,seconds=2.):return _impl(kind).example(kind,seconds)
def apply_pose(binding,r,u):return _impl(binding.kind).apply_pose(binding,r,u)
