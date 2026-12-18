"""Isaac Sim RTX. Video from measured link frames only."""
import os,sys,json,math,argparse
from pathlib import Path
root=Path(__file__).resolve().parents[2]/'runs/octet/stage/stage'
sys.path.insert(0,str(Path(__file__).resolve().parent))
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--render',type=Path,help='Output folder for RTX PNGs. Without this flag, only exercise the Kit timeline.')
p.add_argument('--first',type=int,default=0)
p.add_argument('--count',type=int)
p.add_argument('--width',type=int,default=1920)
p.add_argument('--subframes',type=int,default=4)
p.add_argument('--movie',action='store_true',help='Send RGB frames to ffmpeg for continuous H.264 capture')
p.add_argument('--stride',type=int,choices=(1,2),default=1)
p.add_argument('--sample', action='store_true')
opt=p.parse_args()
import subprocess,time
if opt.movie:assert opt.render

end=9312 if opt.count is None else opt.first+opt.count
assert 0<=opt.first<end<=9312 and opt.width%16==0 and opt.width>=320 and opt.subframes>=1
if opt.render:
 if 'XDG_STATE_HOME' in os.environ:
  os.environ['OPTIX_CACHE_PATH']=str(Path(os.environ['XDG_STATE_HOME'])/'optix')
  Path(os.environ['OPTIX_CACHE_PATH']).mkdir(exist_ok=True)
 from isaacsim import SimulationApp
 opt.render=(Path(os.environ.get('XDG_STATE_HOME','.'))/opt.render).resolve();opt.render.mkdir(exist_ok=True,parents=True)
 gpu=int(os.environ.get('CANON_GPU',0))
 app=SimulationApp({'headless':True,'active_gpu':gpu,'physics_gpu':gpu,'max_gpu_count':1,'extra_args':['--allow-root','--portable','--portable-root',str(Path(os.environ.get('TMPDIR','/tmp'))/'canonkit'),'--/plugins/carb.tasking.plugin/threadCount=12'],'multi_gpu':False,'renderer':'RaytracedLighting','width':opt.width,'height':opt.width*9//16})
else:
 from ensemble_kit import launch
 app=launch()
try:
 import omni.usd,omni.timeline
 from pxr import Usd,UsdGeom
 import numpy as np
 ctx=omni.usd.get_context()
 assert ctx.open_stage(str(root/'Octet.usda'))
 for _ in range(10):app.update()
 s=ctx.get_stage();assert s and all(s.GetPrimAtPath('/World/'+k+'/Links/torso_link') for k in 'guitar harp bass cello violin viola piano marimba'.split()) and s.GetEndTimeCode()==9311
 tl=omni.timeline.get_timeline_interface();tl.pause()
 tl.set_start_time(0);tl.set_end_time(9312/48.)
 cam='/Concert/Cameras/Performance'
 tracks={n:UsdGeom.Xformable(s.GetPrimAtPath('/World/guitar/Links/'+n)) for n in ('left_index_DP','left_elbow_link')}
 if opt.render:
  import omni.replicator.core as rep
  from PIL import Image
  rep.orchestrator.set_capture_on_play(False)
  rp=rep.create.render_product(cam,(opt.width,opt.width*9//16))
  rgb=rep.AnnotatorRegistry.get_annotator('rgb')
  rgb.attach([rp])
  for _ in range(12):app.update()
 previous={};changes={n:0 for n in tracks};err=0
 start=time.monotonic();proc=None
 if opt.movie:
  proc=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-y','-f','rawvideo','-pixel_format','rgb24','-s',f'{opt.width}x{opt.width*9//16}','-framerate',str(48//opt.stride),'-i','pipe:0','-c:v','libx264','-crf','15','-threads','6','-preset','fast','-g',str(96//opt.stride),'-pix_fmt','yuv420p',str(opt.render/'video.mp4')],stdin=subprocess.PIPE)
 frames=range(opt.first,end,opt.stride)
 if opt.sample:
  frames=[(z['first']+z['end_exclusive'])//2 for z in json.loads((root/'shots.json').read_text())]
 cuts={z['first'] for z in json.loads((root/'shots.json').read_text())}
 for i in frames:
  tl.set_current_time(i/48.);tl.commit()
  if opt.render:
   rep.orchestrator.step(rt_subframes=8 if i in cuts else opt.subframes,delta_time=0.0,pause_timeline=True)
   im=np.asarray(rgb.get_data())
   if i==frames[0]:
    for it in range(18):
     print('RGB',i,it,im.shape,im.dtype,float(im.max()) if im.size else None,float(im[:,:,:3].mean()) if im.ndim==3 else None,tl.get_current_time(),flush=True)
     if im.ndim==3 and im.shape[:2]==(opt.width*9//16,opt.width):
      Image.fromarray(im[:,:,:3]).save(opt.render/'first.png')
      if float(im[:,:,:3].std())>1. and it>=2:break
     app.update()
     rep.orchestrator.step(rt_subframes=3,delta_time=0.,pause_timeline=True)
     im=np.asarray(rgb.get_data())
   assert im.ndim==3 and im.shape[:2]==(opt.width*9//16,opt.width) and im.size>0
   if i==frames[0]:assert float(im[:,:,:3].std())>1.,'blank RTX frame'
   if proc:proc.stdin.write(np.ascontiguousarray(im[:,:,:3]).tobytes())
   if not proc or i%240==0 or i==opt.first or i in (240, 880, 1008, 1529, 2097, 2117, 2580, 3383, 3397, 3772, 3778, 4655, 5037, 5307, 6200, 6702, 8520, 8660, 9037, 9100, 9311) or i%480==0:Image.fromarray(im[:,:,:3]).save(opt.render/f'{i:05d}.png')
   if (i-opt.first)%(opt.stride*48)==0:print('RENDER',i,round(time.monotonic()-start,2),flush=True)
  elif (i-opt.first)%48==0:app.update()
  t=tl.get_current_time()*48
  err=max(err,abs(t-i))
  for name,xf in tracks.items():
   m=np.asarray(xf.GetLocalTransformation(t))
   if name in previous and np.max(abs(m-previous[name]))>1e-6:changes[name]+=1
   previous[name]=m
  if i%960==0:print('FRAME',i,t,flush=True)
 if proc:proc.stdin.close();assert proc.wait()==0
 assert err<1.e-4,err
 if opt.first==0 and end==9312:assert min(changes.values())>0,changes
 print('CANON_PLAY_OK',json.dumps(dict(first=opt.first,frames=len(frames),step=opt.stride,render=bool(opt.render),max_time_error_frames=err,changed_frames_on_representative_link=changes)),flush=True)
 if opt.render:
  rgb.detach([rp.path]);rp.destroy()
except BaseException:
 import traceback
 traceback.print_exc()
 print('CAPTURE_FAILED',flush=True)
 raise
finally:app.close()

