"""Local physical-instrument gallery. Each request advances the solver, never a recording."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse, json, math, secrets, threading, time, webbrowser

import numpy as np
from . import library as lib, fingerboard
from .gestures import gesture, pads
from .ringing import drive

# Each named action below is only a convenient trajectory generator. The native
# solvers receive positions, forces or pressure and have no knowledge of the UI.
PANELS={
 'steel_guitar': ('钢弦 · 琴桥 · 面板','拨弦后滑动指腹。负侧移朝向高音弦。',.63,
    [('弦号','',1,6,1,6),('沿弦滑动','mm',-166,110,1,-90),('侧向行程','mm',-8,8,.1,-4),
     ('越过品冠的压入量','mm',0,2.4,.05,1.75),('拨弦强度','×',.3,1.4,.05,1)]),
 'triangle':('击棒 · 悬挂钢杆 · 空气','敲击点沿开口钢杆的中心线移动。缩短行程可以挥空。',.33,
    [('击棒行程','mm',10,32,.2,27),('击点弧长','%',2,98,1,17),('离面角','°',-80,80,1,37),
     ('捏持力','N',0,9,.1,0),('捏持点','%',2,98,1,44)]),
 'grand_piano':('琴键 · 击弦机 · 弦列 · 音板','改变下键时间。慢按时琴槌可能碰不到弦。',.085,
    [('琴键','',1,88,1,40),('下键时间','ms',20,500,1,32),('键程','mm',1,10,.1,10),
     ('延音踏板','%',0,100,1,0),('弱音踏板','%',0,100,1,0)]),
}
for kind,is_small in [('violin',True),('cello',False)]:
    PANELS[kind]=('弓毛 · 弦 · 琴桥 · 琴体','持续运弓时调弓角换弦。弓压和速度共同影响黏滑。',2.,
        [('弓速','m/s',-.65,.65,.01,.24),('弓力','N',0,3,.01,.43 if is_small else 1.15),
         ('弓角','°',-34,34,1,-8 if is_small else -10),
         ('距琴桥','mm',12,140,1,35 if is_small else 68),('制音力','N',0,5,.1,0)])
for kind,west in [('flute',True),('dizi',False)]:
    PANELS[kind]=('射流 · 音孔 · '+('管内空气' if west else '笛膜'),
        '长按送气。可在持续吹奏中改变吹角、指孔开度及'+('漏气面积。' if west else '笛膜张力。'),5. if west else 2.1,
        [('吹压','Pa',0,650,1,140 if west else 240),('吹角','°',-12,12,.1,0),
         ('唇缝','mm',0,2,.05,1),('末端开孔','孔',0,16 if west else 6,.05,0),
         ('漏气面积','mm²',0,2,.01,.02) if west else ('膜张力','×',0,3,.01,1)])
for kind in lib.ADDITIONS:
    PANELS[kind]=lib._engine(kind).panel(kind)
WINDS=('flute','dizi','ocarina','clarinet','oboe','trumpet','trombone','sheng','harmonica','accordion','melodica','recorder','pipe_organ','piccolo','xiao','panpipes','saxophone','cor_anglais','bassoon','suona','guanzi','horn','tuba','hulusi')
GUITARS=('steel_guitar','classical_guitar','electric_guitar')
B=72

def spec(kind):
    chain,note,_,knobs=PANELS[kind]
    family=lib.TYPES[kind]['group']
    bucket=next(i for i,limit in enumerate([3,5,8,12,14,17,21,24,26]) if family<=limit)
    return dict(kind=kind,category=bucket,board=fingerboard.layout(kind) if kind in GUITARS else None,name=lib.TYPES[kind]['name'],chain=chain,note=note,knobs=knobs,
                unit='Pa' if kind in WINDS else 'N',
                sustained=kind in (*WINDS,'violin','cello','erhu','viola','double_bass','zhonghu','gaohu','banhu'))

def clean(kind,params):
    knobs=PANELS[kind][3]
    if not isinstance(params,list) or len(params)!=len(knobs):raise ValueError('invalid controls')
    for x,(_,_,low,high,step,_) in zip(params,knobs):
        if type(x) not in (float,int) or not low<=x<=high:raise ValueError('control outside range')
        if step==1 and int(x)!=x:raise ValueError('expected integer')
    return params

def motion(kind,params,duration=1.2):
    clean(kind,params)
    if kind in lib.ADDITIONS:
        return lib._engine(kind).motion(kind,params,duration)
    a,b,c,d,e=params
    t=np.arange(1+round(duration*lib.RATE))/lib.RATE
    u=np.zeros((len(t),len(lib.controls(kind))))
    def ramp(x,h):
        return .5-.5*np.cos(np.pi*np.clip((t-x)/h,0,1))
    if kind=='steel_guitar':
        u=gesture('diagonal',string=6-int(a),dx=b,travel=c,pressure=d,power=e,duration=duration)
    elif kind=='triangle':
        u=drive(duration,[(.03,b/100,a/27)],yaw=math.radians(c),grip=e/100)
        u[:,3]=d*ramp(.23,.012)
    elif kind=='grand_piano':
        u[:,int(a)-1]=.001*c*(ramp(.015,.001*b)-ramp(.32+.001*b,.042))
        u[:,90]=.01*d*ramp(0,.035)
        u[:,88]=.01*e*ramp(0,.02)
    elif kind in ('violin','cello'):
        u[:,0]=a;u[:,1]=b;u[:,2]=d*.001;u[:,3]=c;u[:,16]=e
    elif kind in ('flute','dizi'):
        u[:,0]=a;u[:,1]=b;u[:,2]=c;u[:,-1]=e
        u[:,3:-1]=np.clip(d-np.arange(u.shape[1]-4)[::-1],0,1)
    return u

class Live:
    def __init__(self,kind,profile="baseline",tool="pad",contact_model="split"):
        self.kind=kind
        self.profile=profile
        self.tool=tool
        self.contact_model=contact_model
        patches={"surface":0.,"lattice":0.,"left_edge":15.,"right_edge":-15.}
        if tool in patches and (kind!="steel_guitar" or contact_model!="coupled"):
            raise ValueError("only coupled steel guitar supports fingertip")
        if tool not in (*patches,"pad","nail","pick","felt","metal") or contact_model not in ("coupled","split"):
            raise ValueError("probe or contact mode")
        if kind not in GUITARS and (tool!="pad" or contact_model!="split"):
            raise ValueError("only guitar contacts")
        options={"tool_contacts":True} if kind in GUITARS else {}
        if tool in patches:options.update(pad_mesh=True,roll_deg=patches[tool])
        if tool=="surface":options.update(footprint_m=.00076,floor_mu=.45)
        if profile!="baseline":
            if kind!="classical_guitar" or profile!="pooled":
                raise ValueError("unexpected body parameters")
            options.update(profile=profile)
        if kind in GUITARS and contact_model!="split":
            options.update(contact_model=contact_model)
        self.pose=None
        self.inst=lib.create(kind,**options)
        self.program=None
        self.cursor=0
        self.mode='idle'
        self.count=0

    def tick(self,event,params,touch=None,feedback=False,pose=None):
        k=self.kind
        params=clean(k,params)
        held=spec(k)['sustained']
        if event=='manual':
            if k not in GUITARS:raise ValueError('not a fingerboard')
            u=fingerboard.manual(self,touch,B)
        elif event in ('demo','trigger'):
            self.mode=event
            self.cursor=0
            self.program=(lib.example(k) if event=='demo' else None if held else motion(k,params))
            self.initial=params.copy()
        elif event=='release':
            self.mode='idle'
        elif event!='next':
            raise ValueError('unknown event')
        end=self.inst.end
        if self.mode=='manual':
            if event!='manual':raise ValueError('manual mode needs coordinates')
        elif self.mode=='idle':
            if end is None:raise ValueError('no gesture')
            u=np.repeat(end[None],B+1,0)
            if k in GUITARS:
                limit=2 if hasattr(self.inst.core,'skin') else 16
                pads(u)[:,:limit,2]=38.
            elif k=='triangle':
                u[:,0]=0.;u[:,3]=0.
            elif k in ('violin','cello','viola','double_bass'):
                u[:,0:2]=0.;u[:,8:]=0.
            elif k in ('erhu','zhonghu','gaohu','banhu'):
                u[:,0:2]=0.;u[:,4:]=0.
            elif k in ('ukulele','zhongruan','mandolin','electric_bass'):
                u[:,2]=.045;u[:,6]=.045
            elif k in WINDS:
                u[:,0]=0.
            elif k in ('grand_piano','upright_piano','harpsichord','clavichord'):u[:]=0.
        elif self.mode=='trigger' and held:
            u=motion(k,params,B/lib.RATE)
            if k=='erhu':
                u[:]=[params[0],params[1],.001*params[2],.001*params[3],2.7 if params[3]>0 else 0.,0.,params[4]]
            if end is None:
                end=u[0].copy()
                end[:2 if k in ('violin','cello','erhu','viola','double_bass','zhonghu','gaohu','banhu') else 1]=0.
        else:
            path=self.program
            if k in GUITARS and self.mode=='trigger' and self.initial!=params:
                self.program=path=motion(k,params)
                self.initial=params.copy()
            u=path[np.minimum(self.cursor+np.arange(B+1),len(path)-1)].copy()
            if self.mode=='trigger' and k=='triangle' and self.cursor>=600:
                u[:,3]=params[3];u[:,4]=params[4]/100
            if self.mode=='trigger' and k=='grand_piano' and self.cursor>120:
                u[:,90]=params[3]/100;u[:,88]=params[4]/100
            if self.mode=='trigger' and self.cursor>120:
                if k=='upright_piano' and params[2:]!=self.initial[2:]:
                    u[:,88:]=np.array(params[2:])*.01
                if k=='electric_bass':u[:,10]=params[4]/100.
            self.cursor+=B
            if self.cursor>=len(path)-1:self.mode='idle'
        if k in GUITARS and self.tool not in ("pad","surface","lattice","left_edge","right_edge") and self.mode!="idle" and self.mode!="demo":
            fingerboard.material(u,self.tool)
        if end is not None:
            # Bridge any change of command over 10 ms. Discrete guitar material
            # selectors are never interpolated, only the three coordinates.
            if k in GUITARS:
                u[0]=end
                a=pads(u)
                for j in range(16):
                    if a[0,j,3] and a[1,j,3] and np.linalg.norm(a[0,j,:3]-a[1,j,:3])>1.:
                        a[:25,j,:3]=np.linspace(a[0,j,:3],a[24,j,:3],25)
            elif self.mode=='idle' or held and self.mode=='trigger' or not np.array_equal(end,u[0]):
                n=24
                u[:n+1]=np.linspace(end,u[n],n+1)
        start=time.perf_counter()
        angles=None
        if self.tool in ('lattice','surface'):
            if pose is None:pose=[0.,0.,0.]
            if (not isinstance(pose,list) or len(pose)!=3 or not all(type(v) in (int,float)
                and abs(v)<=limit for v,limit in zip(pose,[25,20,60]))):raise ValueError('pose outside range')
            target=np.array(pose,dtype=float)
            basepose=target if self.pose is None else self.pose
            angles=np.linspace(basepose,target,B+1).T
            self.pose=target
        r=self.inst.advance(u,angles=angles)
        dt=time.perf_counter()-start
        self.count+=1
        # Same fixed gain for all actions on the same instrument. The common
        # Python API exposes unscaled, unlimited samples.
        pcm=np.tanh(r['audio']*PANELS[k][2]).astype('<f4')
        peak=float(np.abs(r['reaction']).max())
        vib=float(np.abs(r['vibration']).max())
        h=np.array([self.inst.tick,peak,vib,dt*1000.,int(self.mode!='idle')],dtype='<f4')
        data=h.tobytes()+pcm.tobytes()
        if feedback and k in GUITARS:
            data+=fingerboard.packet(self,u,r)
        return data

class Local(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,port=0):
        super().__init__(('127.0.0.1',port),Handler)
        self.lock=threading.Lock()
        self.room=None
        self.arm_rooms={}
        self.order=threading.Condition(self.lock)
        self.key=secrets.token_urlsafe()
        self.url=f'http://127.0.0.1:{self.server_port}'

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*a):pass
    def send(self,body,mime='application/octet-stream',status=200):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')!=self.server.url[7:]:return self.send_error(403)
        if self.path=='/favicon.ico':return self.send(b'', 'image/x-icon',204)
        if self.path=='/arm':
            from .arms import ADAPTERS
            html=(lib.ROOT/'arm.html').read_text(encoding='utf8')
            rows=[dict(kind=k,name=v['name'],chain=PANELS[k][0],gain=PANELS[k][2],
                       family=v['group'],live=k in ADAPTERS) for k,v in lib.TYPES.items() if k in PANELS]
            return self.send(html.replace('__SETUP__',json.dumps(dict(token=self.server.key,items=rows),
                             ensure_ascii=False)).encode(),'text/html; charset=utf-8')
        if self.path in ('/arm.js','/arm_scene.js','/arm.css'):
            return self.send((lib.ROOT/self.path[1:]).read_bytes(),
                             'text/css' if self.path.endswith('css') else 'text/javascript')
        if self.path.startswith('/arm-model/'):
            k=self.path.split('/arm-model/',1)[1]
            if k in lib.ENGINES:
                src=lib.model_path(k).with_name('arm.bin')
                if src.is_file():return self.send(src.read_bytes())
            return self.send_error(404)
        if self.path=='/':
            html=(lib.ROOT/'gallery.html').read_text(encoding='utf8')
            meta=dict(token=self.server.key,arm=True,panels=[spec(k) for k in lib.TYPES if k in lib.ENGINES],size=B)
            return self.send(html.replace('__APP__',json.dumps(meta,ensure_ascii=False)).encode(),
                             'text/html; charset=utf-8')
        if self.path=='/three.js':
            return self.send((lib.ROOT/'three.module.min.js').read_bytes(),'text/javascript')
        if self.path[1:] in lib.ENGINES:
            path=lib.model_path(self.path[1:]).with_name('preview.bin')
            if path.exists():return self.send(path.read_bytes())
        self.send_error(404)
    def do_POST(self):
        s=self.server
        if (self.path not in ('/block','/arm/open','/arm/step') or self.headers.get('Host')!=s.url[7:] or
            self.headers.get('Origin',s.url)!=s.url or self.headers.get('X-Session')!=s.key):
            return self.send_error(403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=(1024 if self.path=='/block' else 4096):
                self.close_connection=True
                return self.send_error(413)
            a=json.loads(self.rfile.read(size))
            k=a['kind']
            if k not in PANELS:raise ValueError()
            if self.path.startswith('/arm/'):
                from .arms import ADAPTERS,Session,encode
                if k not in ADAPTERS:raise ValueError()
                with s.lock:
                    if self.path=='/arm/open':
                        room=Session(k)
                        owner=secrets.token_hex(16)
                        if len(s.arm_rooms)>=4:s.arm_rooms.pop(next(iter(s.arm_rooms)))
                        s.arm_rooms[owner]=room
                        return self.send(encode(dict(owner=owner,**room.info())),'application/json')
                    owner=a['owner']
                    room=s.arm_rooms.get(owner)
                    if not room or room.kind!=k:return self.send_error(409)
                    # Two adjacent commands may arrive over different sockets.
                    # Never advance a stale, skipped, or out-of-order command.
                    if a['seq']==room.frame+1:
                        s.order.wait_for(lambda: a['seq']<=room.frame or owner not in s.arm_rooms,timeout=.45)
                    if a['seq']!=room.frame or s.arm_rooms.get(owner) is not room:
                        return self.send_error(400)
                    del s.arm_rooms[owner]
                    block=room.packet(a)
                    s.arm_rooms[owner]=room
                    s.order.notify_all()
                return self.send(block)
            clean(k,a['params'])
            with s.lock:
                if a.get('start') and a['event'] in ('trigger','demo','manual'):
                    s.room=Live(k,a.get("profile","baseline"),a.get("tool","pad"),a.get("physics","split"))
                    s.owner=a['owner']
                if (s.room is None or s.room.kind!=k or a['owner']!=s.owner or
                    s.room.profile!=a.get('profile','baseline') or s.room.tool!=a.get('tool','pad')
                    or s.room.contact_model!=a.get('physics','split')):
                    return self.send_error(409)
                block=s.room.tick(a['event'],a['params'],a.get('touch'),a.get('feedback') is True,a.get('pose'))
        except (ValueError,KeyError,IndexError,TypeError):return self.send_error(400)
        except FloatingPointError:return self.send_error(422)
        self.send(block)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--open',action='store_true')
    p.add_argument('--arm',action='store_true')
    a=p.parse_args()
    with Local(a.port) as s:
        url=s.url+('/arm' if a.arm else '/')
        print(url,flush=True)
        if a.open:webbrowser.open(url)
        s.serve_forever()

if __name__=='__main__':main()
