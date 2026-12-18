"""Minimal OpenUSD scene binding. The solver owns all acoustic state.
USD is portable geometry + telemetry + motion, not an embedded audio player.
"""
from pathlib import Path
import os
import numpy as np
from pxr import Usd, UsdGeom, Gf, Sdf, Vt
from . import library as lib

def inspect(path):
    """Allow-list engines from the registry. Never execute a module named by an asset."""
    stage=Usd.Stage.Open(str(path))
    if not stage or not stage.GetDefaultPrim():
        raise ValueError('No instrument root')
    p=stage.GetDefaultPrim()
    read=lambda k:p.GetAttribute('rl:'+k).Get()
    k=read('kind')
    if (k not in lib.ENGINES or list(read('controls') or [])!=lib.controls(k)
        or read('controlHz')!=lib.RATE or read('audioHz')!=lib.FS
        or UsdGeom.GetStageMetersPerUnit(stage)!=1. or UsdGeom.GetStageUpAxis(stage)!='Z'):
        raise ValueError('Incompatible instrument asset or control schema')
    return k,p.GetName()

class Binding:
    """Writes poses at the *end* of each submitted block. Full rate audio,
    control clock data and reactions are returned unchanged to the caller.
    """
    def __init__(self,path,output=None):
        path=Path(path).resolve()
        self.kind,root=inspect(path)
        self.base='/'+root
        self.inst=lib.create(self.kind)
        if output:
            output=Path(output).resolve()
            if path==output:raise ValueError('refusing to overwrite the model')
            output.parent.mkdir(parents=True,exist_ok=True)
            self.stage=Usd.Stage.CreateNew(str(output))
            ref=os.path.relpath(path,output.parent)
        else:
            self.stage=Usd.Stage.CreateInMemory()
            ref=str(path)
        s=self.stage
        self.root=s.DefinePrim(self.base,'Xform')
        self.root.GetReferences().AddReference(ref)
        s.SetDefaultPrim(self.root)
        UsdGeom.SetStageMetersPerUnit(s,1.)
        UsdGeom.SetStageUpAxis(s,'Z')
        s.SetTimeCodesPerSecond(lib.FS)
        s.SetFramesPerSecond(60.)
        s.SetStartTimeCode(0.)
        self.rest={}
        self.prev=None
        self.travel=0.
        self.carry=0.
        self.drive={}
        for name in ('control','reaction','vibration'):
            self.drive[name]=self.root.CreateAttribute('rl:state:'+name,Sdf.ValueTypeNames.DoubleArray)
        self.t=0
        self.last_frame=0
        self.authored={}

    def get(self,part,key):
        p=self.stage.GetPrimAtPath(self.base+'/'+part)
        if not p or not p.HasAttribute(key):raise ValueError((self.kind,part,key))
        return p.GetAttribute(key)

    def initial(self,part,key='points'):
        if (part,key) not in self.rest:self.rest[part,key]=np.array(self.get(part,key).Get(),float)
        return self.rest[part,key]

    def set(self,part,key,value):
        attr=self.get(part,key)
        prev=self.authored.get((part,key))
        if prev is None:
            attr.Set(attr.Get(),self.last_frame)
        elif prev<self.last_frame:
            attr.Set(attr.Get(prev),self.last_frame)
        attr.Set(value,self.t)
        self.authored[part,key]=self.t

    def deform(self,part,v):
        pts=Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(v,dtype=np.float32))
        mesh=UsdGeom.Mesh(self.stage.GetPrimAtPath(self.base+'/'+part))
        if self.last_frame==0:
            mesh.GetPointsAttr().Set(mesh.GetPointsAttr().Get(),0)
        mesh.GetPointsAttr().Set(pts,self.t)
        mesh.CreateExtentAttr().Set(UsdGeom.PointBased.ComputeExtent(pts),self.t)

    def guitar(self,r):
        for j,name in enumerate(self.root.GetAttribute('rl:geometryIds').Get()):
            part='Strings/'+name
            v=self.initial(part)
            x=self.inst.last_strings_mm[j]
            disp=np.stack([np.interp(v[:,0],np.linspace(0.,.647909716,len(x)),a) for a in x.T],axis=1)
            self.deform(part,v+disp*.001)
            angle=float(np.degrees(r['wire'][-1,j,5]))
            self.set('Machines/Key'+name,'xformOp:rotateY',angle)
            self.set('Machines/Post'+name,'xformOp:rotateZ',angle/16.)

    def triangle(self,r,a):
        g=self.inst.core
        delta=g.phi@r['vibration'][-1]
        p=self.initial('Bar')
        self.deform('Bar',p+np.repeat(delta,len(p)//len(delta),axis=0))
        e=g.curve(a[1],1);e/=np.linalg.norm(e)
        d=np.array([-e[2]*np.cos(a[2]),np.sin(a[2]),e[0]*np.cos(a[2])])
        dist=g.params[4]+g.diameter/2+.004-r['tip_m'][-1]
        self.set('Beater','xformOp:translate',Gf.Vec3d(*(g.curve(a[1])-dist*d)))
        self.set('Beater','xformOp:orient',Gf.Rotation(Gf.Vec3d(0,.6,.8),Gf.Vec3d(*d)).GetQuat())

    def strings(self,r,u):
        # The hair follows the upper tangent of the four actual string tubes.
        # Rest surface samples are taken from the authored mesh at the contact x.
        a=u[-1]
        theta=np.radians(a[3])
        self.travel+=np.sum(.5*(u[1:,0]+u[:-1,0]))/lib.RATE
        z=[]
        for j in range(4):
            p=self.initial('Strings/Span'+str(j))
            lo=p[p[:,0]<.01]
            hi=p[p[:,0]>.01]
            b=np.clip(a[2]/hi[:,0].mean(),0.,1.)
            s=(1-b)*lo.mean(0)+b*hi.mean(0)
            radius=np.max(np.linalg.norm(lo-lo.mean(0),axis=1))
            z.append(s[2]-s[1]*np.tan(theta)+radius/np.cos(theta))
        height=max(z)+.014*np.clip(1-a[1]/.04,0,1)
        self.set('Bow','xformOp:translate',Gf.Vec3d(a[2],self.travel*np.cos(theta),
                                                   height+self.travel*np.sin(theta)))
        self.set('Bow','xformOp:rotateXYZ',Gf.Vec3f(float(a[3]),0.,0.))

    def piano(self,r,a):
        prev=np.zeros(88) if self.prev is None else self.prev
        active=np.maximum.reduce([abs(r[k][-1]) for k in ('key_m','hammer_m','damper_m','escaped')])
        for i in np.flatnonzero((active+prev)>1.e-10):
            k=f'K{i+1:02d}'
            angle=float(np.degrees(np.arcsin(r['key_m'][-1,i]/.237)))
            self.set('Keys/'+k,'xformOp:rotateX',angle)
            h=r['hammer_m'][-1,i];phi=np.arcsin(h/.125)
            for _ in range(4):
                z=.125*np.sin(phi)+.016*(np.cos(phi)-1)+np.hypot(.0105*np.sin(phi),.016*np.cos(phi))-.016
                phi+=(h-z)/.115
            for part,value in [('Hammer',np.degrees(phi)),('Jack',-14.*r['escaped'][-1,i]),
                               ('Whippen',-1.62*angle),('Repetition',-2.2*angle)]:
                self.set('Actions/'+k+'/'+part,'xformOp:rotateX',float(value))
            if self.stage.GetPrimAtPath(self.base+'/Dampers/'+k):
                rest=self.initial('Dampers/'+k,'xformOp:translate')
                self.set('Dampers/'+k,'xformOp:translate',Gf.Vec3d(*(rest+[0.,0.,r['damper_m'][-1,i]])))
        self.prev=active
        for j,part in enumerate(('UnaCorda','Sostenuto','Sustain')):
            self.set('Pedals/'+part,'xformOp:rotateX',float(9*a[88+j]))

    def advance(self,ctrl):
        u=np.asarray(ctrl,dtype=float)
        r=self.inst.advance(u)
        self.last_frame=self.t
        self.t=self.inst.tick*20
        self.stage.SetEndTimeCode(float(self.t))
        for k,a in self.drive.items():
            v=u[-1] if k=='control' else r[k][-1]
            if self.last_frame==0:
                start=u[0] if k=='control' else np.zeros_like(v)
                a.Set(Vt.DoubleArray.FromNumpy(np.ascontiguousarray(start,dtype=float).ravel()),0)
            a.Set(Vt.DoubleArray.FromNumpy(np.ascontiguousarray(v,dtype=float).ravel()),self.t)
        if self.kind=='steel_guitar':self.guitar(r)
        if self.kind=='triangle':self.triangle(r,u[-1])
        if self.kind in ('violin','cello'):self.strings(r,u)
        if self.kind=='grand_piano':self.piano(r,u[-1])
        if self.kind=='erhu':
            self.travel+=np.sum(.5*(u[1:,0]+u[:-1,0]))/lib.RATE
            xyz=self.initial('Bow','xformOp:translate').copy()
            xyz[0]+=self.travel
            xyz[1]=r['hair_m'][-1]
            xyz[2]=u[-1,2]
            self.set('Bow','xformOp:translate',Gf.Vec3d(*xyz))
        if self.kind=='marimba':
            for side,pos in zip(('Left','Right'),r['mallet_m'][-1]):
                self.set('Mallets/'+side,'xformOp:translate',Gf.Vec3d(*pos))
        if self.kind=='maracas':
            self.set('Vessel','xformOp:translate',Gf.Vec3d(*r['vessel_m'][-1]))
            for j,pos in enumerate(self.inst.core.observe()['grain_m']):
                self.set(f'Grains/G{j+1:02d}','xformOp:translate',Gf.Vec3d(*pos))
        if self.kind=='ocarina':
            for j,q in enumerate(u[-1,2:8],1):
                self.stage.GetPrimAtPath(self.base+f'/Acoustics/Port_{j}').CreateAttribute(
                    'rl:open',Sdf.ValueTypeNames.Double).Set(float(q),self.t)
        if self.kind=='flute':
            for j,v in enumerate(r['opening'][-1]):
                self.set(f'Mechanism/Cup_{j+1:02d}','xformOp:rotateX',float(-15*v))
        if self.kind=='dizi':
            p=self.initial('Body/Dimo').copy()
            w=np.asarray(self.get('Body/Dimo','resonantlab:modeZ').Get())
            p[:,2]+=w*r['membrane_m'][-1]
            self.deform('Body/Dimo',p)
        if self.kind in lib.ADDITIONS:
            hook=getattr(lib._engine(self.kind),'apply_pose',None)
            if hook:hook(self,r,u)
        return r

def replay(kind,out,seconds=2.,fps=60):
    if fps<=0 or lib.RATE%fps:raise ValueError('fps must divide the control rate')
    b=Binding(lib.model_path(kind),out)
    b.stage.SetFramesPerSecond(fps)
    u=lib.example(kind,seconds)
    step=lib.RATE//fps
    audio=np.concatenate([b.advance(u[i:i+step+1])['audio'] for i in range(0,len(u)-1,step)])
    np.testing.assert_array_equal(audio,lib.create(kind).advance(u)['audio'])
    b.stage.GetRootLayer().Save()
    return audio
