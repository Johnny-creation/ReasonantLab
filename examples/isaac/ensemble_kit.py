"""Small isolated headless Isaac Sim launch. No renderer, no CUDA physics."""
from pathlib import Path
import os, sys, traceback

def launch():
    from isaacsim import AppFramework
    r=Path(os.environ['CARB_APP_PATH']).resolve().parent
    argv=['--no-window','--allow-root','--portable','--portable-root',str(Path(os.environ.get('TMPDIR','/tmp'))/'rlkit'),
          '--/app/enableStdoutOutput=true','--/app/extensions/registryEnabled=false',
          '--/renderer/multiGpu/enabled=false','--/renderer/activeGpu=0','--/persistent/physics/overrideGPUSettings=0','--/physics/disableSleeping=false','--/app/renderer/enabled=false',
          '--/plugins/carb.tasking.plugin/threadCount=4']
    for d in ('exts','extscache','kit/exts','kit/extscore','kit/extsPhysics'):
        argv.extend(['--ext-folder',str(r/d)])
    for dep in ('isaacsim.core.version','omni.physx','omni.usd'):
        argv.extend(['--enable',dep])
    print("RL_LAUNCH",flush=True)
    app=AppFramework('resonantlab.cpu',argv)
    print("RL_STARTED",flush=True)
    app.update()
    return app

def cpu_scene(sc):
    from pxr import PhysxSchema
    schema=PhysxSchema.PhysxSceneAPI.Apply(sc.GetPrim())
    schema.CreateEnableGPUDynamicsAttr(False)
    schema.CreateBroadphaseTypeAttr("MBP")
    schema.CreateEnableSceneQuerySupportAttr(True)

def attach(stage):
    from pxr import UsdUtils
    import omni.physx
    api=omni.physx.get_physx_simulation_interface()
    cache=UsdUtils.StageCache.Get()
    sid=cache.Insert(stage)
    print("RL_ATTACH",flush=True)
    api.attach_stage(sid.ToLongInt())
    print("RL_ATTACHED",flush=True)
    return api,sid

def detach(api,sid,release=True):
    from pxr import UsdUtils
    api.detach_stage()
    if release:UsdUtils.StageCache.Get().Erase(sid)

