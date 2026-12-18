"""Twin fixed-link arm controller. Inputs are string/fret gestures, output is Cartesian servo travel."""
import json
from pathlib import Path
from itertools import groupby
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
RATE=2400
BPM=81.22
BEAT=60/BPM
D=np.array([1.346,1.067,.813,.610,.406,.305])
NUT=647.909716
def fret(n):return NUT*2.**(-n/12.)
def y_at(s,x):return (2.5-s)*(10.8-3.6*x/NUT)
def z_at(s,x,f=0):return 11.8475+D[s]-(6. if f==0 else 11.8475-4.94)*min(x/fret(f),1)
def smooth(x):
    u=np.clip(x,0.,1.)
    return u*u*(3-2*u)
def curve(t,knots):
    a,b=np.asarray(knots).T
    if np.any(np.diff(a)<=0):raise ValueError('overlapping motion')
    u=np.clip(t,a[0],a[-1])
    return PchipInterpolator(a,b)(u)
def plan(source='runs/wings/film.json',bars=None):
    j=json.loads(Path(source).read_text())
    motions=[]
    rng=np.random.default_rng(357)
    for bt,notes in groupby(j['events'],key=lambda z:z['beat']):
        g=sorted(notes,key=lambda n:-n['s'])
        if bars and g[0]['bar']>bars:break
        t=.4+bt*BEAT+.0017*np.sin(.87*bt)+rng.normal(0,.00065)
        typ=g[0]['gesture']
        direction=-1 if any(q.get('sweep') for q in g) or bt%1 else 1
        # A compact high register position for the rapid tapped passage.
        tapped=any(n['kind']=='tap_harmonic' or n['kind']=='natural_harmonic' and n['f']==12 for n in g)
        if tapped:
            h=next(n for n in g if n['harm'])
            right=fret(h['f'] if h['kind']=='tap_harmonic' else 0)*.5-36.
        elif 120<bt<123.5 or 234<bt<237.5 or 246<=bt<254:right=278.
        else:right=123+9*np.sin(bt*.29)
        if any(n['kind']=='body_hit' for n in g):right=135.
        weights=(1.09 if bt%2==0 else 1. if bt%1==0 else .92 if bt%.5==0 else .83)
        lx=[]
        for n in g:
            w=6-n['s']
            f=n['f']
            for k in ('peak','touch','release','x','stop','impulse'):n.pop(k,None)
            n['t']=t+((w-2.5)*.00455*direction if typ=='brush' else rng.uniform(-.00065,.00065))
            n['end']=n['t']+n['dur']*BEAT
            nat=n['kind']=='natural_harmonic'
            tap=n['kind']=='tap_harmonic' or nat and f==12
            n['need']=0 if nat else max(f,0)
            n['style']='left' if n['kind'] in ('hammer','slide','shift_slide') else 'touch' if tap else 'nail' if f<0 else 'sweep' if typ=='brush' else 'pluck'
            n['power']=weights*(1.08 if n.get('accent') else 1.)*rng.uniform(.949,1.052)
            n['lx']=float(fret(f)+min(.34*(fret(f-1)-fret(f)),6.4)) if f>0 and not nat else (NUT*.75 if f==5 else NUT*2/3.) if nat and not tap else None
            if n['lx']:lx.append(n['lx'])
            n['x']=.001*(.5*fret(n['need']) if tap else right-17+5*(2.5-w))
        low=max(301,max(lx)-60) if lx else 301
        high=min(580,min(lx)+60) if lx else 580
        if high<right+136:right=high-136
        low=max(low,right+136)
        if high<low-1e-5:raise ValueError((bt,low,high))
        motions.append(dict(t=t,bt=bt,g=g,right=right,lo=low,hi=high,ideal=np.mean(lx) if lx else None))
    # Match velocity over flats. Project adjacent poses onto both stroke limits.
    left=np.array([np.clip(s['ideal'] if s['ideal'] is not None else 465,s['lo'],s['hi']) for s in motions])
    right=np.array([s['right'] for s in motions])
    lo=np.array([s['lo'] for s in motions]);hi=np.array([s['hi'] for s in motions])
    rmin=np.array([max([.001]+[n['x'] for n in s['g']])*1000-37.4 for s in motions])
    rmax=np.array([min(n['x'] for n in s['g'])*1000+37.4 for s in motions])
    for k in range(32):
        left=np.clip(.92*gaussian_filter1d(left,1.5)+.08*left,lo,hi)
        right=np.clip(gaussian_filter1d(right,1.),rmin,np.minimum(rmax,left-136.))
    bars=bars or j['bars']
    dur=round((.40+bars*2*BEAT+2.4)*30)/30
    ticks=np.arange(round(dur*RATE)+1)/RATE
    keys=[]
    for k,s in enumerate(motions):
        keys.append((s['t']-.020,left[k],right[k]))
        keys.append((s['t']+.019,left[k],right[k]))
    keys=np.array(keys);times=keys[:,0]
    # Work in mm until the exported scene.
    centers=np.column_stack([curve(ticks,keys[:,[0,i]]) for i in (1,2)])
    # Statically independent heads, fixed non-overlapping travel ranges.
    tips=np.zeros((len(ticks),13,3),'f')
    tips[:,:6,0]=centers[:,0,None]
    tips[:,6:12,0]=centers[:,1,None]
    tips[:,:6,2]=17.;tips[:,6:12,2]=26.
    tips[:,12,:]=np.column_stack([centers[:,1]-25,np.full(len(ticks),-61.),np.full(len(ticks),22.)])
    for w in range(6):
        groups=[]
        for k,s in enumerate(motions):
            for n in s['g']:
                if 6-n['s']==w:groups.append((k,n))
        holds=[]
        for i,(k,n) in enumerate(groups):
            s=motions[k];x=n['lx'];t=s['t']
            if not x:continue
            slide=n['kind'] in ('slide','shift_slide')
            hammer=n['kind']=='hammer'
            start=t if slide or hammer else t-.020
            end=t+min(.8,BEAT*n['dur']+.22)
            if n['kind']=='natural_harmonic':end=t+.048
            if i==len(groups)-1:end=dur-.18
            if i+1<len(groups):
                nxt,n2=groups[i+1]
                dt=motions[nxt]['t']-t
                end=min(end,t+dt-min(.073,.45*dt))
                if n2['lx']==x:end=t+dt-.022
            end=max(t+.024,end)
            if holds and holds[-1][2]==x and start-holds[-1][1]<.012:
                holds[-1][1]=end
            else:holds.append([start,end,x,n['kind']=='natural_harmonic',slide,hammer])
        # Release in time for long shifts, allowing a continuous traverse.
        for i in range(len(holds)-1):
            nxt=holds[i+1]
            if not nxt[4]:
                flight=.032+abs(nxt[2]-holds[i][2])*.00068
                holds[i][1]=max(holds[i][0]+.070,min(holds[i][1],nxt[0]-flight))
        # A carriage tracks the wrist at rest. Limit relative slide travel.
        L=tips[:,w]
        for i,(t,end,x,nat,slide,hammer) in enumerate(holds):
            pre=.093 if not i else min(.085,(t-holds[i-1][1])*.5)
            post=.090 if i==len(holds)-1 else min(.085,(holds[i+1][0]-end)*.5)
            m=slice(max(0,round((t-pre)*RATE)),round((end+post)*RATE))
            u=ticks[m]
            q=smooth((u-t+pre)/max(.0001,.72*pre))*smooth((end+post-u)/max(.0001,.72*post))
            L[m,0]+=q*(x-L[m,0])
            z=smooth((u-t+.66*pre)/max(.0001,.66*pre))*smooth((end+.65*post-u)/max(.0001,.65*post))
            if hammer:z=smooth((u-t+.0045)/.006)*smooth((end+.65*post-u)/max(.0001,.65*post))
            press=z_at(w,x)-.51 if nat else 3.63+.24*D[w]
            L[m,2]+=(press-L[m,2])*z
            if i and slide:
                start=holds[i-1][1]
                m=slice(round(start*RATE),round(t*RATE)+1)
                L[m,0]=holds[i-1][2]+(x-holds[i-1][2])*smooth((ticks[m]-start)/(t-start))
                L[m,2]=press
        # Transfer along the guide only once between stops. No return to
        # home is required between consecutive positions on the same string.
        if holds:
            keys=[]
            for i,(t,end,x,nat,slide,hammer) in enumerate(holds):
                front=.0004 if slide else .011
                if keys and t-front<=keys[-1][0]:front=.0002
                keys.extend([(t-front,x),(end,x)])
            L[:,0]=curve(ticks,keys)
        L[:,0]=np.clip(L[:,0],centers[:,0]-62,centers[:,0]+62)
        L[:,0]=gaussian_filter1d(L[:,0],RATE*.003)
        L[:,0]=np.clip(L[:,0],centers[:,0]-62,centers[:,0]+62)
        R=tips[:,6+w]
        for k,n in groups:
            if n['style']=='left':continue
            t=n['t'];style=n['style'];x=n['x']*1e3
            m=slice(round((t-.044)*RATE),round((t+.044)*RATE)+1)
            u=ticks[m]-t
            q=smooth((u+.044)/.028)*smooth((.044-u)/.028)
            R[m,0]+=q*(x-R[m,0])
            level=z_at(w,x,n['need'])
            dep=(2.81 if style=='nail' else 2.45 if style=='touch' else 1.73)*n['power']*(1.09 if w in (0,1) else 1.)
            if style in ('nail','touch'):
                times=[-.044,-.019,-.004,-.0016,0.,.0014,.004,.017,.044]
                zs=[26,level+10,level+4,level+1,level-dep,level-.45,level+2,level+10,26]
            else:
                times=[-.044,-.012,-.0047,-.002,0,.001,.00165,.0028,.014,.044]
                zs=[26,level+5,level+1,level-dep*.58,level-dep,level-dep*.89,level+.1,level+3.,level+7,26]
                R[m,1]=np.interp(u,[-.044,-.006,0,.002,.014,.044],[0,-1.1,-.7,1.4,1.45,0])
            R[m,2]=PchipInterpolator(times,zs)(u)
        if groups:
            keys=[]
            for k,n in groups:
                if n['style']!='left':
                    keys.extend([(n['t']-.011,1000*n['x']),(n['t']+.011,1000*n['x'])])
            if keys:R[:,0]=curve(ticks,keys)
        R[:,0]=np.clip(R[:,0],centers[:,1]-37.9,centers[:,1]+37.9)
        R[:,0]=gaussian_filter1d(R[:,0],RATE*.0025)
        R[:,0]=np.clip(R[:,0],centers[:,1]-37.9,centers[:,1]+37.9)
        L[:,1]=y_at(w,L[:,0]);R[:,1]+=y_at(w,R[:,0])
    for s in motions:
        if any(n['f']<0 for n in s['g']):
            t=s['t'];m=slice(round((t-.04)*RATE),round((t+.04)*RATE))
            intensity=1.26 if any(n['kind']=='body_hit' for n in s['g']) else .58
            tips[m,12,2]=PchipInterpolator([-.04,-.01,-.002,.0005,.003,.014,.04],[22,10,3,-intensity,2.7,12,22])(ticks[m]-t)
    return ticks,centers,tips,motions,dur
def save_scene(out,ctr,tips):
    np.savez(out,centers=(ctr[:-1:40]*.001).astype('f'),tips=(tips[:-1:40]*.001).astype('f'))
if __name__=='__main__':
    ticks,ctr,tips,seq,dur=plan()
    print(ctr.min(0),ctr.max(0),np.min(ctr[:,0]-ctr[:,1]),np.max(np.abs(np.diff(ctr,axis=0)),axis=0)*2.4,np.min(tips[:,:6,0]-tips[:,6:12,0]))
    save_scene('runs/hands/mech.npz',ctr,tips)
