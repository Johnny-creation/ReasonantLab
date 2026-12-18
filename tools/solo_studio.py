"""Isaac Sim: shoot one archived performer at a time against a seamless studio wall."""
import argparse
import json
import os
from pathlib import Path
import subprocess

# first frame, aim, eye, width at focus (m), camera travel (fraction of frame)
SHOTS = {
    "violin": (2047, (-1.96, -0.56, 1.155), (-1.04, -2.55, 2.8), 1.19, .018),
    "viola": (2358, (-3.17, -0.02, 1.135), (-1.24, -1.28, 2.73), 1.19, .018),
    "cello": (7675, (2.055, -0.5, 0.906), (0.015, -2.06, 1.78), 1.99, .018),
    "harp": (2926, (3.28, 0.16, 0.942), (5.2, -2.07, 1.918), 1.78, .018),
    "guitar": (6579, (0.772, -1.04, 1.038), (0.92, -3.03, 1.47), 1.39, .018),
    "bass": (6977, (-0.708, -1.001, 1.044), (-1.07, -3.082, 1.638), 1.43, .018),
    "marimba": (5588, (1.33, 2.04, 1.291), (0.61, -0.36, 2.676), 1.57, .018),
    "piano": (3239, (-2.871, 2.16, 1.267), (-3.481, 3.595, 2.66), 1.57, .018),
}
N = 240
RATE = 48


def studio(directory, source, name):
    from pxr import Gf, Usd, UsdGeom as G, UsdLux, UsdShade, Sdf
    import math
    start, aim, eye, gate, travel = SHOTS[name]
    target, origin, up = Gf.Vec3d(*aim), Gf.Vec3d(*eye), Gf.Vec3d(0, 0, 1)
    back = origin - target
    right = Gf.Cross(up, back).GetNormalized()
    front = Gf.Cross(up, right).GetNormalized()
    # Keep only the material library from Hall. Load just one moving seat.
    stage = Usd.Stage.CreateInMemory()
    for path in ("/Concert/L000_hall", "/Concert/Apron", "/Concert/Stalls",
                 "/Concert/Lights", "/Concert/Cameras"):
        stage.OverridePrim(path).SetActive(False)
    stage.SetFramesPerSecond(RATE)
    stage.SetTimeCodesPerSecond(RATE)
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(9311)
    G.SetStageUpAxis(stage, G.Tokens.z)
    G.SetStageMetersPerUnit(stage, 1.)
    G.Xform.Define(stage, "/Studio")
    camera = G.Camera.Define(stage, "/Studio/Lens")
    camera.CreateHorizontalApertureAttr(.36)
    camera.CreateVerticalApertureAttr(.27)
    camera.CreateFocalLengthAttr(.36 * back.GetLength() / gate)
    camera.CreateClippingRangeAttr((.03, 40))
    camera.CreateFStopAttr(7.1)
    camera.CreateFocusDistanceAttr(back.GetLength())
    tr = camera.AddTransformOp()
    for i in range(N):
        t = i / (N-1)
        c = t*t*(3-2*t) - .5
        look = origin + right*(c*travel*gate) - back*(.025*c)
        view = Gf.Matrix4d().SetLookAt(look, target, up).GetInverse()
        if not i:
            tr.Set(view)
        tr.Set(view, start+i)
    # A real curved cyclorama, lit by the same sources as hands and instruments.
    floor = .32 if name in ("piano", "marimba") else 0.
    foot = Gf.Vec3d(aim[0], aim[1], floor-.001)
    profile = [(-8., 0.), (1.58, 0.)]
    for i in range(1, 49):
        r = math.pi*.5*i/48
        profile.append((1.58 + 1.78*math.sin(r), 1.78*(1.-math.cos(r))))
    profile.append((3.36, 9.))
    wall = G.Mesh.Define(stage, "/Studio/Cyclorama")
    verts = [Gf.Vec3f(foot + front*d + up*h + right*x) for d, h in profile for x in (-10., 10.)]
    wall.CreatePointsAttr(verts)
    wall.CreateFaceVertexCountsAttr([4]*(len(profile)-1))
    wall.CreateFaceVertexIndicesAttr([j for i in range(0,len(verts)-2,2) for j in [i,i+1,i+3,i+2]])
    wall.CreateSubdivisionSchemeAttr("none")
    wall.CreateDoubleSidedAttr(True)
    mat = UsdShade.Material.Define(stage, "/Studio/Backdrop")
    shade = UsdShade.Shader.Define(stage, "/Studio/Backdrop/Surface")
    shade.CreateIdAttr("UsdPreviewSurface")
    shade.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set((.032,.029,.030))
    shade.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(.93)
    mat.CreateSurfaceOutput().ConnectToSource(shade.ConnectableAPI(), "surface")
    UsdShade.MaterialBindingAPI.Apply(wall.GetPrim()).Bind(mat)
    for key, rough in (("Ceramic",.275),("Obsidian",.225)):
        stage.OverridePrim("/World/Materials/"+key+"/Surface").CreateAttribute(
            "inputs:roughness", Sdf.ValueTypeNames.Float).Set(rough)
    for tag, pos, size, power, tint in [
        ("Softbox", (-2.3,-2.75,3.45), (2.45,2.25), 8380, (1.,.926,.83)),
        ("Fill", (2.85,-1.75,1.65), (1.85,2.5), 2460, (.69,.82,1.)),
        ("Edge", (1.,1.7,2.25), (2.,.6), 12600, (1.,.728,.46)),
    ]:
        light = UsdLux.RectLight.Define(stage, "/Studio/"+tag)
        light.CreateIntensityAttr(power)
        light.CreateColorAttr(tint)
        light.CreateWidthAttr(size[0])
        light.CreateHeightAttr(size[1])
        loc = target + right*pos[0] + front*pos[1] + up*pos[2]
        light.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(loc,target,up).GetInverse())
    sky = UsdLux.DomeLight.Define(stage, "/Studio/Sky")
    sky.CreateIntensityAttr(555.)
    sky.CreateColorAttr((.768,.855,1.))
    layer = directory/(name+".usda")
    root = stage.GetRootLayer()
    root.subLayerPaths = [str(source/"Hall.usdc"),str(source/(name+".usdc"))]
    root.Export(str(layer))
    return layer


def render(app, args):
    import omni.usd
    import omni.timeline
    import omni.replicator.core as rep
    from pxr import UsdGeom
    import numpy as np
    from PIL import Image
    w, h = args.width, args.width*3//4
    rep.orchestrator.set_capture_on_play(False)
    for name in args.seats:
        out = args.out / name
        out.mkdir(parents=True, exist_ok=True)
        layer = studio(out, args.source, name)
        ctx = omni.usd.get_context()
        assert ctx.open_stage(str(layer))
        for _ in range(10):
            app.update()
        stage = ctx.get_stage()
        players = [p.GetName() for p in stage.GetPrimAtPath("/Concert/Players").GetChildren()]
        assert players == [name], players
        assert all(not stage.GetPrimAtPath("/World/"+s+"/Links") for s in SHOTS if s != name)
        tracks = {k: UsdGeom.Xformable(stage.GetPrimAtPath(f"/World/{name}/Links/{k}"))
                  for k in ("left_wrist_yaw_link", "right_wrist_yaw_link")}
        tl = omni.timeline.get_timeline_interface()
        tl.pause()
        tl.set_start_time(0)
        tl.set_end_time(9312/RATE)
        start = SHOTS[name][0]
        tl.set_current_time(start/RATE)
        tl.commit()
        product = rep.create.render_product("/Studio/Lens",(w,h))
        reader = rep.AnnotatorRegistry.get_annotator("rgb")
        reader.attach([product])
        for _ in range(12):
            app.update()
        frames = [0, 60, 120, 180, N-1] if args.preview else range(N)
        proc = None
        changed = dict.fromkeys(tracks,0)
        prior = {}
        delta = 0
        if not args.preview:
            proc = subprocess.Popen(["ffmpeg","-loglevel","error","-nostdin","-y","-f","rawvideo",
                "-pix_fmt","rgb24","-s",f"{w}x{h}","-framerate",str(RATE),"-i","pipe:0",
                "-c:v","libx264","-threads","5","-crf","14","-preset","fast","-pix_fmt","yuv420p",
                str(out/"silent.mp4")],stdin=subprocess.PIPE)
        try:
            for j in frames:
                i = start+j
                tl.set_current_time(i/RATE)
                tl.commit()
                for _ in range(4 if j == 0 else 1):
                    rep.orchestrator.step(rt_subframes=10 if j == 0 or args.preview else args.samples,
                                          delta_time=0.,pause_timeline=True)
                rgb = np.asarray(reader.get_data())
                assert rgb.shape[:2] == (h,w)
                if args.preview or j in (0,60,120,180,N-1):
                    assert rgb[:,:,:3].std() > 2
                    Image.fromarray(rgb[:,:,:3]).save(out/f"{j:03}.jpg",quality=96)
                    print(name,i,flush=True)
                if proc:
                    proc.stdin.write(np.ascontiguousarray(rgb[:,:,:3]).tobytes())
                t = tl.get_current_time()*RATE
                delta = max(delta,abs(t-i))
                for key, xf in tracks.items():
                    m = np.array(xf.GetLocalTransformation(t))
                    if key in prior and np.max(np.abs(m-prior[key]))>1e-6:
                        changed[key]+=1
                    prior[key]=m
        finally:
            if proc:
                proc.stdin.close()
                assert proc.wait()==0
        assert delta < 1e-4
        data = dict(seat=name, first=start, fps=RATE, frames=len(frames), max_error_frames=delta,
                    players=players, wrist_changes=changed, resolution=[w,h], renderer="Isaac Sim RTX",
                    preview=args.preview, subframes=10 if args.preview else args.samples)
        (out/"capture.json").write_text(json.dumps(data,indent=2)+"\n")
        print("SOLO_OK", json.dumps(data),flush=True)
        reader.detach([product.path])
        product.destroy()
        ctx.close_stage()
        for _ in range(5):
            app.update()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seats",nargs="+",choices=sorted(SHOTS))
    parser.add_argument("--width",type=int,default=1440)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--samples",type=int,default=6)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--source",required=True,type=Path)
    args=parser.parse_args()
    args.source=args.source.resolve()
    args.out=args.out.resolve()
    from isaacsim import SimulationApp
    gpu=int(os.environ.get("CANON_GPU",0))
    if "XDG_STATE_HOME" in os.environ:
        os.environ["OPTIX_CACHE_PATH"]=str(Path(os.environ["XDG_STATE_HOME"])/"optix")
        Path(os.environ["OPTIX_CACHE_PATH"]).mkdir(exist_ok=True)
    app=SimulationApp({"headless":True,"active_gpu":gpu,"physics_gpu":gpu,"max_gpu_count":1,
        "extra_args":["--allow-root","--portable","--portable-root",str(Path(os.environ["TMPDIR"])/"studiokit"),
                      "--/plugins/carb.tasking.plugin/threadCount=12"],
        "multi_gpu":False,"renderer":"RaytracedLighting","width":args.width,"height":args.width*3//4})
    try:
        render(app,args)
    except BaseException:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__=="__main__":
    main()
