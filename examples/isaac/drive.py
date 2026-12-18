"""Isaac Sim / PhysX, isolated instrument-free reach test. Only drive targets are writable after attach."""
import os,sys,json,time,argparse,hashlib
from pathlib import Path
base=Path(__file__).resolve().parents[2]/'runs/octet/motion/concert'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ensemble_kit import launch,cpu_scene,attach,detach
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('seats',nargs='+')
parser.add_argument('--frames',type=int,default=9312)
parser.add_argument('--rate',type=int,default=240)
parser.add_argument('--out',type=Path,default=base/'results'/'drive')
parser.add_argument('--rest',action='store_true')
parser.add_argument('--no-self',action='store_true',help='For diagnosis of convex envelope effects only')
parser.set_defaults(neck=False)
parser.add_argument('--velocity',action='store_true',help='Supply bounded joint target rate from each position interval')
opt=parser.parse_args()
assert opt.rate>=240 and opt.rate%48==0 and 1<=opt.frames<=9312
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def trial(k):
 from pxr import Usd,UsdPhysics as P,PhysicsSchemaTools,PhysxSchema
 import omni.physx as phys
 import numpy as np
 from collections import Counter
 start=time.monotonic()
 p=base/'scenes'/f'{k}.usdc';meta=json.loads(p.with_suffix('.json').read_text())
 data=base/'targets'/f'{k}.npz'
 robot=(base/'rigs'/json.loads((base/'rigs'/f'{k}.json').read_text())['robot_file']).resolve()
 assert sha(p)==meta['scene_sha256'] and sha(data)==meta['target_sha256'] and sha(robot)==meta['urdf_sha256']
 s=Usd.Stage.Open(str(p));s.SetEditTarget(s.GetSessionLayer())
 u=np.load(data)
 sc=P.Scene.Get(s,'/World/PhysicsScene');cpu_scene(sc)
 PhysxSchema.PhysxSceneAPI.Apply(sc.GetPrim()).CreateTimeStepsPerSecondAttr(opt.rate)
 assert abs(sc.GetGravityMagnitudeAttr().Get()-9.81)<.001
 if not opt.no_self:
  PhysxSchema.PhysxArticulationAPI.Apply(s.GetPrimAtPath(meta['articulation'])).CreateSleepThresholdAttr(0.)
 if opt.no_self:PhysxSchema.PhysxArticulationAPI.Apply(s.GetPrimAtPath(meta['articulation'])).CreateEnabledSelfCollisionsAttr(False)
 names=list(meta['joints']);ids=[meta['joints'][n]['column'] for n in names]
 assert np.all(u['names'][ids]==np.array(names))
 q=np.rad2deg(u['q'][:opt.frames,ids]);targets=[];velocity=[]
 actual=np.rad2deg(u['unbiased'][:opt.frames,ids]);ref=np.rad2deg(u['v'][:opt.frames,ids])
 if opt.rest:q[:]=q[0];actual[:]=actual[0];ref[:]=0
 for j,n in enumerate(names):
  prim=s.GetPrimAtPath(meta['articulation']+'/Joints/'+n)
  st=PhysxSchema.JointStateAPI.Apply(prim,'angular')
  initial=float(np.rad2deg(u['unbiased'][0,ids[j]])) if "unbiased" in u else float(q[0,j])
  st.CreatePositionAttr(initial);st.CreateVelocityAttr(0.)
  drv=P.DriveAPI.Get(prim,'angular');targets.append(drv.GetTargetPositionAttr())
  velocity.append(drv.GetTargetVelocityAttr())
  targets[-1].Set(float(q[0,j]))
  assert abs(drv.GetMaxForceAttr().Get()-meta['joints'][n]['limit_Nm'])<1.e-4
 paths=list(meta['links'].values());frames=np.empty((len(q),len(paths),7),'f')
 impulses=[];hits=Counter();worst={};steps=opt.rate//48
 def contact(headers,points):
  for h in headers:
   if h.num_contact_data==0:continue
   key='|'.join(sorted(str(PhysicsSchemaTools.intToSdfPath(a)).split('/')[-1] for a in (h.collider0,h.collider1)))
   hits[key]+=1
   for i in range(h.contact_data_offset,h.contact_data_offset+h.num_contact_data):
    sep=float(points[i].separation)
    if sep<worst.get(key,[1.e6])[0]:worst[key]=[sep,frame]
 iface=phys.get_physx_interface();api,sid=attach(s);frame=0
 sub=api.subscribe_contact_report_events(contact)
 try:
  now=0;prev=q[0].copy()
  for frame in range(len(q)):
   # At t=0 allow a fixed hold for gravity settling. No teleport/reset.
   a,b=q[max(0,frame-1)],q[frame]
   nsub=steps if frame else opt.rate//4
   if opt.velocity:
    vv=ref[frame]
    for i in np.flatnonzero(abs(vv-vel_pre)>1.e-6) if frame else []:velocity[i].Set(float(vv[i]))
    vel_pre=vv
   for j in range(nsub):
    cmd=a+(b-a)*((j+1)/nsub)
    for i in np.flatnonzero(abs(cmd-prev)>1.e-6):targets[i].Set(float(cmd[i]))
    prev=cmd
    now+=1;api.simulate(1./opt.rate,now/opt.rate);api.fetch_results()
   v=[iface.get_rigidbody_transformation(path) for path in paths]
   if not all(item['ret_val'] for item in v):raise RuntimeError('readback failed')
   frames[frame]=[[*r['position'],*r['rotation']]for r in v]
   if frame%600==0:print('STEP',k,frame,round(time.monotonic()-start,2),len(hits),flush=True)
 finally:
  sub=None;detach(api,sid)
 assert np.isfinite(frames).all()
 out=opt.out;out.mkdir(exist_ok=True,parents=True)
 np.savez_compressed(out/(k+'.npz'),poses=frames,links=list(meta['links']),names=names)
 doc=dict(awake=not opt.no_self,target_velocity=opt.velocity,seat=k,scene_sha256=sha(p),target_sha256=sha(data),urdf_sha256=sha(robot),frames=len(q),dof=len(names),rate=opt.rate,steps=now,gravity=9.81,hold_s=.25,rest=opt.rest,self_collision=not opt.no_self,contact_records=hits,worst_contact_m_frame=worst,elapsed_s=time.monotonic()-start)
 (out/(k+'.json')).write_text(json.dumps(doc,indent=2))
 print('MECH_OK',k,len(q),len(hits),round(doc['elapsed_s'],2),flush=True)
if __name__=='__main__':
 app=launch()
 try:
  for k in opt.seats:trial(k)
 finally:app.close()

