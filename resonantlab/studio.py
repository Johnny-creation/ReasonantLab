"""Local 48 kHz duplex instrument. No reference waveforms or sample assets required."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,base64,json,math,queue,threading,time,uuid
import numpy as np
from .live import Instrument,NAMES
PROFILE=Path(__file__).with_name('steel.json')
AUDIO_GAIN=.12
class Studio(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def allowed(self):
        host=self.headers.get('Host')
        return host in [f'{h}:{self.server.server_port}' for h in ('localhost','127.0.0.1')] and self.headers.get('Origin') in (None,'http://'+host)
    def reply(self,status,body=b'',mime='text/plain'):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        if not self.allowed():return self.reply(403)
        if self.path!='/pluck':return self.reply(404)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<512 or self.headers.get_content_type()!='application/json':raise ValueError
            o=json.loads(self.rfile.read(size))
            s=o['string'];p=float(o['position']);level=o['level']
            if s not in NAMES+('all',) or level not in ('01','02','03') or not .04<=p<=.60:raise ValueError
        except (ValueError,KeyError,TypeError):return self.reply(400)
        with self.server.lock:
            if self.server.channel is None:return self.reply(409)
            try:self.server.channel.put_nowait((s,p,level))
            except queue.Full:return self.reply(429)
        self.reply(204)
    def do_GET(self):
        if not self.allowed():return self.reply(403)
        if self.path=='/':
            return self.reply(200,Path(__file__).with_suffix('.html').read_bytes(),'text/html; charset=utf-8')
        if self.path!='/stream':return self.reply(404)
        g=Instrument(self.server.profile)
        channel=queue.Queue(maxsize=12)
        with self.server.lock:self.server.channel=channel
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream')
        self.send_header('Cache-Control','no-cache')
        self.send_header('Connection','close')
        self.end_headers()
        self.close_connection=True
        start=time.perf_counter()
        pending=[];i=0;busy=0
        try:
            while self.server.channel is channel:
                remain=start+.020*i-time.perf_counter()
                if remain>0:time.sleep(remain)
                if not channel.empty():
                    s,p,level=channel.get_nowait()
                    pending=[(name,level,p) for name in (NAMES if s=='all' else (s,))]
                if pending and not g.active and i>=busy:
                    g.pluck(*pending.pop(0));busy=i+3
                block=g.advance(96)
                out=(block[:,0]*AUDIO_GAIN).astype('<f4')
                msg={'pcm':base64.b64encode(out).decode('ascii'),'index':i,
                    'force':float(block[:,1].max()),'energy':g.d.energies().tolist()}
                self.wfile.write(('data: '+json.dumps(msg)+'\n\n').encode())
                i+=1
        except (BrokenPipeError,ConnectionResetError):pass
        finally:
            with self.server.lock:
                if self.server.channel is channel:self.server.channel=None
def serve(port=0,profile=PROFILE):
    Instrument(profile)
    with ThreadingHTTPServer(('127.0.0.1',port),Studio) as s:
        s.lock=threading.Lock();s.channel=None;s.profile=profile
        print(f'ResonantLab six-string  http://127.0.0.1:{s.server_port}/',flush=True)
        try:s.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--profile',type=Path,default=PROFILE)
    a=p.parse_args();serve(a.port,a.profile)
