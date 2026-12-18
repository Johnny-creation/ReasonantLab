"""Loopback streaming adapter. Audio, shapes, and contacts share one persistent state."""
import argparse, base64, json, queue, threading, time, webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
import numpy as np
from .studio import Studio
from .continuum import Guitar, empty, pads, RATE, SCALE, dex_inputs
from .gestures import OPS, MATERIALS, gesture, tool

def request(obj):
    if not isinstance(obj,dict) or obj.get('op') not in (*OPS,'drag','song','lift'):raise ValueError()
    args={'op':obj['op'],'string':obj.get('string',0),'fret':obj.get('fret',5),
          'material':obj.get('material','pad')}
    if type(args['string']) is not int or type(args['fret']) is not int or not (
        0<=args['string']<6 and 1<=args['fret']<=20 and args['material'] in MATERIALS):raise ValueError()
    limits={'power':(.3,1.5,1.),'pos':(.05,.85,.22),'angle':(-24,24,0.),'travel':(-7,7,4.)}
    if args['op']=='drag':
        limits.update(x=(4,643,125),y=(-36,36,0))
        if type(obj.get('down')) is not bool:raise ValueError()
        args['down']=obj['down']
    for key,(lo,hi,v) in limits.items():
        z=obj.get(key,v)
        if type(z) not in (float,int) or not lo<=z<=hi:raise ValueError()
        args[key]=float(z)
    return args

def plan(film):
    from .dexstage import project
    from .dexplan import render_gestures
    _,p,a,_,_,rock=render_gestures(json.loads(Path(film).read_text()))
    return project(p,a,rock)

class Session:
    def __init__(self,sequence=None):
        self.sequence=sequence
        self.g=Guitar()
        self.reset()
    def reset(self):
        self.g.reset()
        self.knobs=np.zeros(6)
        self.slots=[None]*7
        self.cursor=None
        self.markers=[]
        self.counter=0
        self.drag=self.target=None
        self.deadline=0
    def command(self,m):
        op=m['op']
        if op=='reset':self.reset()
        elif op=='song':
            if self.sequence is None or any(e is not None for e in self.slots[:5]):return False
            self.cursor=0
        elif op=='lift':
            self.cursor=None
        elif op=='tune':self.knobs[m['string']]=m['angle']
        elif op=='drag':
            self.target=m
            self.deadline=self.counter+RATE*2
            if self.drag is None:self.drag=np.array([m['x'],m['y'],25.])
        else:
            k=next((i for i,x in enumerate(self.slots) if x is None and (i>=5 or self.cursor is None)),None)
            if k is None:return False
            c=gesture(**m)
            # Remove free flight beyond the release of the tool.
            stop=round(RATE*(.25 if op in ('pluck','sweep','rake','top','back','side','slap',
                                           'harmonic','tap_harmonic') else .95))
            self.slots[k]=(pads(c[:stop+1])[:,:2].copy(),0)
        return True
    def step(self,n=48):
        c=empty(n/RATE);c[:,144:]=self.knobs
        a=pads(c)
        if self.cursor is not None:
            idx=self.cursor
            hand=self.sequence[idx:idx+n+1]
            a[:len(hand),:10]=pads(dex_inputs(hand))[:,:10]
            self.cursor=idx+n if idx+n<len(self.sequence)-1 else None
        for k,entry in enumerate(self.slots):
            if entry is None:continue
            src,j=entry
            count=min(len(src)-j,n+1)
            a[:count,2*k:2*k+2,:]=src[j:j+count]
            self.slots[k]=(src,j+n) if j+n<len(src)-1 else None
        if self.drag is not None:
            m=self.target;x,y=m['x'],m['y']
            # Cursor height relative to fret tops (or free string beyond neck).
            down=m['down'] and self.counter<self.deadline
            z=(7.1-3.*m['power'] if x>=205 else 12.65-6*x/SCALE-2.3*m['power']) if down else 25.
            dest=np.array([x,y,z])
            delta=dest-self.drag
            # Limit the tip velocity even if the pointing device skips frames.
            move=np.clip(delta, -np.array([2.,.65,1.1])*n/RATE*1000,
                                np.array([2.,.65,1.1])*n/RATE*1000)
            traj=self.drag+np.linspace(0,1,n+1)[:,None]*move
            tool(a,15,*traj.T,m['material'],span=1.35 if m['material']=='pad' else 0.)
            self.drag=traj[-1].copy()
            if not down and self.drag[2]>=24.99:self.drag=None
        self.counter+=n
        r=self.g.advance(c,stride=n)
        self.markers=[]
        if self.cursor is not None:
            norm=np.linalg.norm(r.force[:,:10],axis=2)
            for i in range(1,10):
                k=int(np.argmax(norm[:,i]))
                if norm[k,i]>.025:
                    self.markers.append([i,round(a[k,i,0],2),round(a[k,i,1],2)])
        return r

def packet(result,i):
    # Constant gain plus soft output protection. No feedback into the solver.
    pcm=np.tanh(result.audio*.42).astype('<f4')
    return dict(i=i,pcm=base64.b64encode(pcm).decode(),
                shape=(-result.xyz[-1,:,:,1]).astype(float).round(4).tolist(),
                tension=result['tension'][-1].round(4).tolist(),
                force=float(np.linalg.norm(result.force,axis=2).max()),
                friction=float(np.linalg.norm(result.force[:,:,:2],axis=2).max()),
                frets=result['fret'].max(0).astype(int).tolist(),
                broken=result['broken'][-1].astype(int).tolist(),
                energy=float(result.body[-1]+result['wire_energy'][-1].sum()))

class Handler(Studio):
    def do_POST(self):
        if not self.allowed():return self.reply(403)
        if self.path!='/action':return self.reply(404)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<1024 or self.headers.get_content_type()!='application/json':raise ValueError()
            m=request(json.loads(self.rfile.read(n)))
        except (ValueError,TypeError,KeyError):return self.reply(400)
        if m['op']=='song' and self.server.sequence is None:return self.reply(409)
        with self.server.lock:
            q=self.server.channel
            if q is None:return self.reply(409)
            try:q.put_nowait(m)
            except queue.Full:return self.reply(429)
        self.reply(204)
    def do_GET(self):
        if not self.allowed():return self.reply(403)
        if self.path=='/':
            html=Path(__file__).with_suffix('.html').read_bytes()
            if self.server.sequence is not None:html=html.replace(b'id="song" hidden',b'id="song"')
            return self.reply(200,html,'text/html; charset=utf-8')
        if self.path!='/stream':return self.reply(404)
        session=Session(self.server.sequence)
        q=queue.Queue(maxsize=24)
        with self.server.lock:self.server.channel=q
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream')
        self.send_header('Cache-Control','no-store')
        self.send_header('Connection','close')
        self.end_headers()
        self.close_connection=True
        i=0;start=time.perf_counter()
        try:
            while self.server.channel is q:
                delta=start+.020*i-time.perf_counter()
                if delta>0:time.sleep(delta)
                if delta<-.35:start=time.perf_counter()-.020*i
                while not q.empty():
                    m=q.get_nowait()
                    if not session.command(m):
                        self.wfile.write(b'event: busy\ndata: 1\n\n')
                frame=packet(session.step(),i)
                frame['song']=None if session.cursor is None else round(session.cursor/RATE,3)
                frame['tips']=session.markers
                self.wfile.write(('data: '+json.dumps(frame,separators=(',',':'),allow_nan=False)+'\n\n').encode())
                i+=1
        except (BrokenPipeError,ConnectionResetError):pass
        finally:
            with self.server.lock:
                if self.server.channel is q:self.server.channel=None

def serve(port=0,launch=False,film=None):
    Guitar()
    sequence=plan(film) if film else None
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as s:
        s.lock=threading.Lock();s.channel=None;s.sequence=sequence
        url=f'http://127.0.0.1:{s.server_port}/'
        print('ResonantLab',url,flush=True)
        if launch:webbrowser.open(url)
        try:s.serve_forever()
        except KeyboardInterrupt:pass
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=0)
    ap.add_argument('--open',action='store_true')
    candidate=Path('runs/wings/film.json')
    ap.add_argument('--film',default=str(candidate) if candidate.is_file() else None)
    a=ap.parse_args()
    serve(a.port,a.open,a.film)
if __name__=='__main__':main()
