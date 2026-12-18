"""URDF kinematics. All public angles are absolute radians, local offsets in metres."""
from pathlib import Path
import json,xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial.transform import Rotation as R
base=Path(__file__).resolve().parents[2]
def xyz(e,k='xyz',s='0 0 0'):return np.fromstring(e.get(k,s) if e is not None else s,sep=' ')
def origin(e):
 a=e.find('origin')
 m=np.eye(4);m[:3,3]=xyz(a);m[:3,:3]=R.from_euler('xyz',xyz(a,'rpy')).as_matrix()
 return m
class Chain:
 def __init__(self,seat):
  self.seat=seat
  self.conf=json.loads((base/'rigs'/'octet'/f'{seat}.json').read_text())
  self.root=np.array(self.conf['root_world']);self.kind=self.conf['robot']
  self.path=(base/'rigs'/'octet'/self.conf['robot_file']).resolve()
  self.u=ET.parse(self.path)
  self.links={e.get('name'):e for e in self.u.findall('link')}
  pending=list(self.u.findall('joint'));seen={'pelvis'};self.j={};self.names=[];self.limits=[];self.mimic={}
  while pending:
   old=len(pending)
   for e in pending[:]:
    parent=e.find('parent').get('link');child=e.find('child').get('link')
    if parent not in seen:continue
    assert child not in seen
    seen.add(child);pending.remove(e)
    n=e.get('name');u=None
    if e.get('type')!='fixed':
     assert e.get('type')=='revolute'
     self.names.append(n);u=xyz(e.find('axis'));u/=np.linalg.norm(u)
     self.limits.append([float(e.find('limit').get(v)) for v in ['lower','upper','velocity','effort']])
     m=e.find('mimic')
     if m is not None:self.mimic[n]=(m.get('joint'),float(m.get('multiplier',1)),float(m.get('offset',0)))
    self.j[n]=(parent,child,origin(e),u)
   assert len(pending)<old
  self.idx={k:i for i,k in enumerate(self.names)}
  self.lo,self.hi,self.speed,self.effort=np.array(self.limits).T
  self.active=[n for n in self.names if n not in self.mimic]; self.fps=self.conf['fps']
 def coupled(self,q):
  for n,(p,c,o) in self.mimic.items():q[...,self.idx[n]]=q[...,self.idx[p]]*c+o
  return q
 def forward(self,q,subset=None,axes=None):
  q=np.atleast_2d(q);m={'pelvis':np.broadcast_to(self.root,(len(q),4,4))}
  for name,(p,c,a,u) in self.j.items():
   if subset is not None and name not in subset:continue
   if p not in m:raise ValueError(p)
   b=m[p]@a
   if u is not None:
    if axes is not None:axes[name]=(b[:,:3,3],b[:,:3,:3]@u)
    b[:,:3,:3]=b[:,:3,:3]@R.from_rotvec(q[:,self.idx[name],None]*u).as_matrix()
   m[c]=b
  return m
def summary(x):
 x=np.asarray(x,dtype=float)
 return {'median':float(np.median(x)),'p95':float(np.percentile(x,95)),'max':float(x.max()),'worst_frame':int(np.argmax(x))}
def write(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False))

