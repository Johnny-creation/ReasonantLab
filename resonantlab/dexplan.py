"""Score-to-motion controller. Millimetres, seconds, digit IDs thumb through little.
One continuous set of targets per hand. No event table is passed to the acoustics.
"""
from pathlib import Path
from itertools import groupby,combinations
import json
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from .dexkin import LP,RP,LREST,REST,RAD,solve
RATE=2400
BPM=81.22
BEAT=60/BPM
D=np.array([1.346,1.067,.813,.610,.406,.305])
NUT=647.909716
def fret(n):return NUT*2.**(-n/12.)
def y_at(s,x):return (2.5-s)*(10.8-3.6*x/NUT)
def z_at(s,x,f=0):
    h=11.8475+D[s]
    length=fret(f)
    return h-(6. if f==0 else 11.8475-4.94)*min(x/length,1)
def smooth(x):
    u=np.clip(x,0.,1.)
    return u*u*(3-2*u)

def fingering(g,center):
    targets={}
    for n in g:
        q=n['f'];s=6-n['s']
        if q>0 and n['kind']!='natural_harmonic':
            targets.setdefault(q,[]).append(s)
    holds=[]
    for q in sorted(targets):
        wires=sorted(targets[q])
        groups=[[wires[0]]]
        for s in wires[1:]:
            if any(groups[-1][-1]<6-i['s']<s and i['f']!=q for i in g):
                groups.append([s])
            else:groups[-1].append(s)
        for k,a in enumerate(groups):
            width=fret(q-1)-fret(q)
            x=fret(q)+(min(6.4,.38*width) if len(groups)==1 else 2.7+k*min(15.5,width-5.4))
            holds.append([x,y_at(a[0],x),y_at(a[0],x)-y_at(a[-1],x),q,a])
    # Downstream contacts at the 5th/7th nodes, including a full barre if needed.
    for q in (5,7,12):
        wires=sorted(6-n['s'] for n in g if n['kind']=='natural_harmonic' and n['f']==q)
        if not wires:continue
        pos=NUT*(.75 if q==5 else 2/3 if q==7 else .5)
        if q==12:continue
        if holds and max(abs(h[0]-pos) for h in holds)>74:continue
        holds.append([pos,y_at(wires[0],pos),y_at(wires[0],pos)-y_at(wires[-1],pos),-q,wires])
    if not holds:return center,{}
    holds.sort(key=lambda h:(-h[0],-h[1]))
    best=1e9
    for digits in combinations(range(1,5),len(holds)):
        offsets=np.array([t[0]-LP[i,0] for i,t in zip(digits,holds)])
        x=max(332.,.94*np.mean(offsets)+.06*center)
        err=0
        for off,f,(_,y,ext,q,wires) in zip(offsets,digits,holds):
            err+=1.4*(x-off)**2+.3*(y-LREST[f,1])**2
            if ext>10:err+=420*(f!=1)
            if f==4 and y>3:err+=600
            if f==4 and y>15:err+=2000
            if wires[0]==0:err+=240*(f-1)**2
        err+=.24*(center-x)**2
        if err<best:
            best=err;selection=dict(zip(digits,holds));cx=x
    return cx,selection

def schedule(film):
    rng=np.random.default_rng(571)
    prev=466
    seq=[]
    for bt,notes in groupby(film['events'],key=lambda z:z['beat']):
        g=sorted(notes,key=lambda n:-n['s'])
        t=.40+bt*BEAT+.0018*np.sin(.89*bt)+rng.normal(0,.0008)
        left,h=fingering(g,prev)
        # Keep fingertips to the right of the tapping hand during neck transfers.
        if left<397 and any(n['kind']=='tap_harmonic' and n['f']==0 for n in g):
            if len(h)==1:
                old=next(iter(h));v=h[old]
                if v[0]<399 and v[1]>8:
                    h={2:v};left=v[0]-LP[2,0]
            if not h:left=max(left,403.)
        if h:prev=left
        mode=g[0]['gesture']
        active=[6-n['s'] for n in g]
        harm=[n for n in g if n['harm']]
        right_nodes={6-n['s'] for n in harm if n['kind']=='tap_harmonic' or not any(v[3]<0 and 6-n['s'] in v[4] for v in h.values())}
        zone=119+13*np.sin(bt*.294)+3*np.sin(bt*.78)
        if right_nodes:
            f=next((n['f'] for n in harm if n['kind']=='tap_harmonic'),0)
            zone=fret(f)*.5-28
        elif 234.25<bt<237.35 or 119<bt<124:
            if any(abs(bt-n['beat'])<.45 and n['kind']=='tap_harmonic' for n in film['events']):zone=266.
        if any(n['kind']=='body_hit' for n in g):zone=101.
        if any(n['kind'] in ('hammer','slide','shift_slide') for n in g) and bt>=246:zone=289.
        for n in g:
            for key in ['peak','touch','release','x','end','impulse','stop']:n.pop(key,None)
            n['t']=t
            n['end']=t+BEAT*n['dur']
            n['left']=next((i for i,v in h.items() if 6-n['s'] in v[4]),0)
        seq.append(dict(t=t,beat=bt,g=g,h=h,cx=left,rx=zone,mode=mode,nodes=right_nodes))
    return seq

def render_gestures(film,bars=None):
    seq=schedule(film)
    if bars:seq=[g for g in seq if g['beat']<bars*2]
    else:bars=film['bars']
    dur=round((.4+bars*2*BEAT+2.4)*30)/30
    count=round(dur*RATE)
    tick=np.arange(count+1)/RATE
    palms=np.zeros((count+1,2,3),'f')
    for hand,tag in enumerate(['cx','rx']):
        times=[s['t'] for s in seq];pos=[s[tag] for s in seq]
        if not hand:
            ix=[j for j,s in enumerate(seq) if s['h'] or s['nodes']]
            times=[times[i] for i in ix];pos=[pos[i] for i in ix]
        keys=[];vals=[]
        for k,(t,x) in enumerate(zip(times,pos)):
            front=.026 if hand else .030
            back=min(.041,.215*(times[k+1]-t)) if k<len(times)-1 else .095
            keys.extend([t-front,t+back]);vals.extend([x,x])
        palms[:,hand,0]=np.interp(tick,keys,vals)
    # curved wrist path, driven by preparation/follow-through.
    for side in range(2):
        for i in range(2):palms[:,side,0]=gaussian_filter1d(palms[:,side,0],.015*RATE)
    palms[:,1,1]=-5.+2*np.sin(tick*4.4)
    palms[:,1,2]=2*np.sin(tick*6.8)
    palms[:,0,1]=1.5*np.sin(tick*3.2)
    # The neck heel limits the rear thumb at high positions.
    palms[:,0,0]=np.maximum(palms[:,0,0],332.)
    for s in seq:
        t=s['t']
        sl=slice(round((t-.078)*RATE),round((t+.078)*RATE))
        u=(tick[sl]-t)/.078
        pulse=(1-u**2)**2
        power=1. if s['mode'] in ('brush','slap') or s['nodes'] else .48
        turn=1 if any(q.get('sweep') for q in s['g']) or s['beat']%1 else -1.
        # Wrist leads strokes, then follows them through. Targets remain in world space.
        swing=turn*power*18*u
        if not s['nodes'] and (s['mode']=='brush' or len(s['g'])>=5 and s['mode']=='together'):
            # Carry the index with the wrist as a wide brush crosses the string bed.
            swing=turn*20*np.tanh(u/.32)
        palms[sl,1,1]+=swing*pulse
        palms[sl,1,2]-=power*6*pulse
        palms[sl,1,0]+=power*6*u*pulse
        palms[sl,0,2]+=1.75*u*pulse
    a=np.empty((count+1,2,5,5),'f')
    a[:,:,:,:3]=palms[:,:,None,:]+np.stack([LREST,REST])
    a[:,:,:,3:]=0.
    # Left hand. Hold through repeated notes, but release before open-string attacks.
    for i in range(1,5):
        keys=[]
        for j,s in enumerate(seq):
            val=s['h'].get(i)
            if val is None:continue
            x,y,span,f,strings=val
            nt=seq[j+1]['t'] if j<len(seq)-1 else dur-.21
            t=s['t']
            hammer=any(n['kind']=='hammer' and n['left']==i for n in s['g'])
            slide=any(n['kind'] in ('slide','shift_slide') and n['left']==i for n in s['g'])
            start=t+(0 if hammer or slide else -.019)
            finish=min(t+(.052 if f<0 else .86),nt-min(.094,(nt-t)*.56))
            # A pressed finger must release before the wrist leaves this position.
            k0=round(t*RATE);k1=round(finish*RATE)
            outside=np.flatnonzero(np.abs(palms[k0:k1,0,0]+LP[i,0]-x)>17.)
            if len(outside):finish=min(finish,t+max(.022,outside[0]/RATE-.023))
            if j==len(seq)-1:finish=dur-.12
            if keys and keys[-1][4]==f and abs(x-keys[-1][2])<1 and abs(y-keys[-1][3])<1 and abs(keys[-1][5]-span)<1 and start-keys[-1][1]<.14 and f>0:
                keys[-1][1]=finish;continue
            keys.append([start,finish,x,y,f,span,strings[0],hammer,slide])
        for k,(t,end,x,y,f,span,s,hamm,slide) in enumerate(keys):
            pre=min(.079,(t-keys[k-1][1])*.5) if k else .16
            post=min(.078,(keys[k+1][0]-end)*.5) if k+1<len(keys) else .085
            ins=max(0,int((t-pre)*RATE));outs=min(len(tick),int((end+post)*RATE)+1)
            u=tick[ins:outs]
            d=a[ins:outs,0,i]
            xy=smooth((u-t+pre)/max(.001,.91*pre))*smooth((end+post-u)/max(.001,.91*post))
            z=smooth((u-t+pre*.65)/max(.001,.65*pre))*smooth((end+post*.7-u)/max(.001,.7*post))
            if hamm:z=smooth((u-t+.004)/.006)*smooth((end+post*.7-u)/max(.001,.7*post))
            z0=(3.26 if f>0 else z_at(s,x)-.56)+RAD[i]
            d[:,0]+=xy*(x-d[:,0]);d[:,1]+=xy*(y-d[:,1]);d[:,2]+=z*(z0-d[:,2])
            d[:,3]=span*xy
            if f<0:d[:,4]=xy
            if slide and k and t-keys[k-1][1]<.21:
                p=keys[k-1];start=p[1];m=slice(round(start*RATE),round(t*RATE)+1)
                w=smooth((tick[m]-start)/(t-start))
                a[m,0,i,0]=(1-w)*p[2]+w*x
                a[m,0,i,1]=(1-w)*p[3]+w*y
                a[m,0,i,2]=z0;a[m,0,i,3]=span
    # Right hand. Each stroke is a single anatomical actuator, potentially across several wires.
    rng=np.random.default_rng(331)
    for j,s in enumerate(seq):
        t=s['t']; zone=s['rx'];g=s['g'];bt=s['beat'];mode=s['mode']
        mute=[6-n['s'] for n in g if n['f']<0]
        legato=[6-n['s'] for n in g if n['kind'] in ('hammer','slide','shift_slide')]
        normal=[6-n['s'] for n in g if 6-n['s'] not in mute+legato and 6-n['s'] not in s['nodes']]
        intensity=(1.10 if bt%2==0 else 1.0 if bt%1==0 else .89 if bt%.5==0 else .83)*rng.uniform(.94,1.07)
        if any(q.get('accent') for q in g):intensity*=1.1
        def stroke(f,wires,style,dir=1):
            if not wires:return
            wires=sorted(wires)
            tap=style=='touch'
            dead=style=='nail'
            brush=style=='sweep'
            x=zone+REST[f,0]
            if tap:x=zone+28.
            if f==0 and s['nodes']:x=zone-4
            if f==0 and dead:x=zone+38
            if f==0 and len(wires)>1:x=zone+38 if not s['nodes'] else zone-4
            high,low=y_at(wires[0],x),y_at(wires[-1],x)
            y=(high+low)*.5
            # A single straight digit can lay across several adjacent strings.
            span=(high-low) if not brush else 0
            if tap:y=low
            if not tap and not brush:y=low
            fnum=next((n['f'] for n in g if 6-n['s']==wires[0]),0)
            if any(n['kind']=='natural_harmonic' and 6-n['s']==wires[0] for n in g):fnum=0
            level=z_at(wires[0],x,max(0,fnum))
            if brush:level=max(8.2,level-1.24)
            depth=(1.86 if brush else 2.2 if dead else 1.94 if tap else 1.76)*intensity
            if f==0:depth*=1.08
            onset=t+rng.uniform(-.00055,.00055)
            if brush:
                half=(high-low)/2
                span_s=(len(wires)-1)*.00305
                dir=1. if any(q.get('sweep') for q in g) or bt%1 else -1.
                ts=[-.077,-span_s-.013,-span_s-.0035,-span_s,span_s,span_s+.0035,span_s+.013,.077]
                ys=np.array([-half-14,-half-9,-half-6,-half,half,half+6,half+10,half+13])*dir+y
                zs=[13,6.4,1.65,-depth,-depth+.15,1.65,6.4,11]
            else:
                ts=[-.077,-.014,-.004,-.0010,.0007,.0018,.004,.018,.077]
                ys=np.array([-5,-4,-2.9,-1.4,.1,1.9,4.8,8.5,6.])*dir+y
                zs=[13,6,1.3,-depth*.69,-depth,-depth*.85,.5,8,12]
                if tap or dead:
                    ys=np.full(len(ts),y)
                    zs=[19,11,4,.5,-depth,-.75,1,11,14]
                    if dead:zs[4]=-depth*1.35
                if span>0:ys=np.full(len(ts),y)
            region=slice(max(int((onset+ts[0])*RATE),0),min(int((onset+ts[-1])*RATE)+1,count+1))
            u=tick[region]-onset; d=a[region,1,f]
            mix=smooth((u-ts[0])/.051)*smooth((ts[-1]-u)/.051)
            p=PchipInterpolator(ts,np.column_stack([ys,zs]))(u)
            if brush:
                # Taper the stroke toward the treble strings, which sit closer to the fingerboard.
                p[:,1]-=.46*np.clip((high-p[:,0])/max(1,high-low),0.,1.)
            # The hand transports the relaxed fingers during a large position shift.
            xdrive=x+np.clip(palms[region,1,0]-zone,-80,80)*smooth((abs(u)-.018)/.022)
            d[:,0]+=mix*(xdrive-d[:,0])
            d[:,1]+=mix*(p[:,0]-d[:,1])
            d[:,2]+=mix*(level+RAD[f]+p[:,1]-d[:,2])
            d[:,3]=span*mix;d[:,4]=mix*(1 if tap else 2 if dead else 0)
            for n in g:
                w=6-n['s']
                if w in wires:
                    n['right']=f;n['style']=style;n['x']=x*.001
                    n['t']=onset+(dir*(y_at(w,x)-y)/(max(1,high-low))*span_s*2 if brush else 0.)
        if s['nodes']:stroke(1,list(s['nodes']),'touch')
        if mute:
            if len(mute)==1:stroke(2 if mute[0]>=2 else 0,mute,'nail')
            elif len(mute)<=3:
                lead=1 if mute[0]<2 else 2
                stroke(lead,mute[:1],'nail');stroke(lead+1,mute[1:],'nail')
            else:
                stroke(1,mute[:2],'nail');stroke(2,mute[2:4],'nail');stroke(3,mute[4:],'nail')
        if normal:
            if len(normal)>4 and normal[-1]-normal[0]+1!=len(normal):
                gap=next(k for k in range(1,len(normal)) if normal[k]-normal[k-1]>1)
                stroke(0,normal[:gap],'single' if gap==1 else 'sweep',-1)
                stroke(1,normal[gap:],'sweep')
            elif len(normal)>4 or mode=='brush' and not s['nodes']:stroke(1,normal,'sweep')
            elif s['nodes'] or mute:
                stroke(0,normal,'sweep' if len(normal)>1 else 'single',-1)
            else:
                fs={1:[0] if normal[0]<2 else [1],2:([0,1] if normal[0]<2 else [1,2]),3:[0,1,2],4:[0,1,2,3]}[len(normal)]
                if normal[0]>=1 and len(normal)==3:fs=[1,2,3]
                for fi,w in zip(fs,normal):stroke(fi,[w],'pluck',-1 if fi==0 else 1)
        if mute:
            # Small-finger percussion on the solid top to the treble side of the hole.
            z=any(q['kind']=='body_hit' for q in g)
            m=slice(round((t-.045)*RATE),round((t+.043)*RATE))
            u=tick[m]-t;d=a[m,1,4]
            v=smooth((u+.045)/.035)*smooth((.043-u)/.033)
            d[:,0]+=v*(palms[m,1,0]-42-d[:,0]);d[:,1]+=v*(-51.3-d[:,1])
            zz=PchipInterpolator([-.045,-.009,-.002,.001,.004,.013,.043],[30,15,3,-(2.45 if z else .95),3,15,30])(u)
            d[:,2]+=v*(zz+RAD[4]-d[:,2])
        for n in g:
            if 'right' not in n:
                n.update(style='left',right=-1,x=0.001*fret(n['f']))
    # Only the active string region is reachable. A thumb excursion
    # follows the bass side of the hand, not the fretted face.
    a[:,0,0,2]-=np.maximum(0.,(371.-palms[:,0,0])*.09)
    # The 4 fretting digits spread together during a shift. Preserve the
    # loaded contact, steer unloaded neighbours away before they descend.
    tx=a[:,0,1:,0];mobility=smooth((a[:,0,1:,2]-12.)/8.)
    for r in range(3):
        for i in [0,1,2,1,0]:
            u=mobility[:,i];v=mobility[:,i+1]
            short=np.maximum(0,16.8-(tx[:,i]-tx[:,i+1]))
            step=short/(u+v+.019)
            tx[:,i]+=u*step;tx[:,i+1]-=v*step
    # Rock the complete palm around the finger bases to prepare the next stroke.
    rock=np.zeros_like(palms)
    rock[:,1,0]=.33*(palms[:,1,1]+5.)
    rock[:,1,1]=.36*palms[:,1,2]
    rock[:,1,2]=.30*(palms[:,1,1]+5.)+1.3*np.sin(2.3*tick)
    rock[:,0,0]=.22*palms[:,0,2]
    rock[:,0,2]=1.25*np.sin(1.9*tick)
    return tick,palms,a,seq,dur,rock
