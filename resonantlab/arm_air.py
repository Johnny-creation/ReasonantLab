"""Pallet instruments actuated by hand, without a simulated mouth.
A strap couples the left carriage to the accordion. Key load is a spring
estimate, separate from the flue / reed pressure returned by the solver.
"""
import numpy as np
from . import library as lib

KINDS=('pipe_organ','accordion')

class Adapter:
    def __init__(self,kind):
        self.inst=lib.create(kind)
        self.organ=kind=='pipe_organ'
        if self.organ:
            white=[0,2,4,5,7,9,11,12]
            zones=[]
            for i in range(13):
                x,y,z,w,h=((.0235*(white.index(i)-3.5),0.,0.,.02255,.055) if i in white else
                          (.0235*(white.index(i-1)-3),.069,.0115,.0102,.077))
                zones.append(dict(x=x,y=y,z=z,w=w,h=h,label='键 '+str(i+1),pivot=[.1075,-.007],arm=.1075-y))
            org=[0.,-.1715,.167]
            home=[[-.08225,0.,.014],[-.03525,0.,.014]]
            guide='风箱恒压供气 700 Pa。下压琴键打开气阀，保持键深，听管中气柱起振。'
        else:
            org=[0.,0.,.0858]
            zones=[dict(x=.098 if i<7 else -.098,y=.017*(i-3) if i<7 else .027*(i-7.5),
                        z=0.,w=.0144,h=.0144,label='钮 '+str(i+1)) for i in range(9)]
            home=[[-.098,0.,.012],[.098,.017,.012]]
            guide='右手按住音钮，切到左手沿 X 缓慢往返推拉风箱。左手以腕带连接，静止时不供气。'
        self.spec=dict(origin=org,axes=np.eye(3).tolist(),home=home,tools=['finger']*2,radius=[.0045]*2,
                       span=.60 if self.organ else .38,guide=guide,zones=zones,
                       tuning='右 5 键 ≈ C3 · 本排无 C4' if self.organ else '右 5 钮 · 推箱接近 C5，拉箱音高不同')
        self.geo=np.array([[z[c] for c in 'xyzwh'] for z in zones]).T
        self.last=0.
    def advance(self,tips,roll,pedals):
        x,y,z,w,h=self.geo
        a,b,c=tips.transpose(2,0,1)[:,:,:,None]
        r=.0045
        u=np.zeros((len(a),len(self.inst.keys)))
        if self.organ:
            d=np.maximum(abs(a-x)-w/2,0.)**2+np.maximum(abs(b-y)-h/2,0.)**2
            stroke=.009
            u[:,0]=700.
            u[:,14]=1.
        else:
            dx=np.clip(tips[:,0,0]+.098,-.074,.064)
            # A limited-speed carriage follows the strapped wrist.
            pos=np.empty(len(a));pos[0]=self.last
            for j in range(1,len(a)):
                pos[j]=np.clip(dx[j],pos[j-1]-.065/2400,pos[j-1]+.065/2400)
            self.last=pos[-1]
            u[1:,0]=np.diff(pos)*2.4e6
            d=np.maximum(np.hypot(a-x-pos[:,None,None]*(x<0),b-y)-.0072,0.)**2
            stroke=.0045
        reach=np.sqrt(np.maximum(0.,r*r-d))-r
        dep=np.where(d<r*r,np.clip(z+reach-c,0.,stroke),0.)
        depth=dep.max(axis=1)
        u[:,1:-1]=depth if self.organ else depth/stroke
        if self.inst.end is not None:u[0]=self.inst.end
        result=self.inst.advance(u)
        render=tips[-1].copy()
        render[:,2]=np.maximum(render[:,2],np.where(d[-1]<r*r,z+reach[-1]-depth[-1],-np.inf).max(axis=1))
        active=np.flatnonzero(depth.max(axis=0)>0).tolist()
        parts={}
        if not self.organ:
            parts['Left']=dict(shift=[self.last,0,0])
            parts['Pleats']=dict(pivot=[.063,0,0],scale=[1-self.last/.126,1,1])
        detail=('供气 700 Pa' if self.organ else '风箱 %+.1f mm/s'%u[-1,0])+' · 开阀 %d'%len(active)
        return result['audio'],dict(force=(dep.sum(axis=2).max(axis=0)*160.).tolist(),
            hit=bool(active),detail=detail,active=active,depths=depth[-1].tolist(),renderTips=render.tolist(),
            parts=parts,offset=self.last)

def probe(kind):
    a,b=Adapter(kind).spec['home']
    d=b[:2]+[-.008]
    return [(.06,a,b),(.05,a,d),(.5,[-.09,0,.012] if kind=='accordion' else a,d),(.09,a,b)]

