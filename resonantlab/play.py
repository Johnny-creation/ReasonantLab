"""Local physical-instrument player. Run with python -m resonantlab.play."""
import argparse
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import math
from pathlib import Path
from threading import Lock

import numpy as np

from . import guitar, meter, triangle

_solver_lock = Lock()

# Limits are for the demo controls only. The underlying solvers expose SI parameters.
CONTROLS = {
    'guitar': [
        ('tension', '琴弦张力', 'N', 78, 125, 1, 104),
        ('force', '拨弦力', 'N', 0, 1.50, .025, .75),
        ('position', '拨弦位置 · 自琴桥起', '%', 5, 95, 1, 22),
        ('loss', '模态损耗', '×', .5, 3, .05, 1),
    ],
    'triangle': [
        ('length', '名义边长', 'mm', 175, 195, .1, 180),
        ('speed', '击槌初速', 'm/s', 0, 1.4, .05, .9),
        ('position', '击点 · 沿杆弧长', '%', 4, 96, 1, 17),
        ('loss', '模态损耗', '×', .5, 3, .05, 1),
    ],
}


def render(request):
    if not isinstance(request, dict):
        raise ValueError('参数应为对象')
    kind = request.get('instrument')
    if not isinstance(kind, str) or kind not in CONTROLS:
        raise ValueError('未知乐器')
    if set(request) - {'instrument', *(spec[0] for spec in CONTROLS[kind])}:
        raise ValueError('未知控制参数')
    values = {}
    for name, label, _, low, high, _, default in CONTROLS[kind]:
        value = request.get(name, default)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{label}超出控制范围')
        values[name] = float(value)
    position = values['position'] / 100.
    if kind == 'guitar':
        body = guitar.Guitar(tension=values['tension'], loss_scale=values['loss'])
        take = guitar.simulate(guitar=body, force=values['force'], position=position)
    else:
        take = triangle.simulate(length=values['length']/1000, speed=values['speed'],
                                 position=position, loss=values['loss'])
    pcm = BytesIO()
    meter.write(pcm, take['audio'], take['sample_rate'])
    data = pcm.getvalue()
    fs, signal = meter.read(BytesIO(data))
    hz, mag = meter.spectrum(signal[fs//4:fs*7//4],fs)
    try:
        measured = meter.measure(BytesIO(data), kind)
    except ValueError:
        # Near a node the tracked partial can fall below the meter's floor.
        # Preserve a valid recording and explicitly show an absent peak.
        measured = {'peak':float(np.max(np.abs(signal))), 'silence':False,
                    'strongest_hz':meter.estimate(hz, mag, (40,17500)),
                    'rms_dbfs':float(10*np.log10(np.mean(signal[4800:23040]**2)+1e-25))}
    # Peak hold on a logarithmic 50 Hz to 16 kHz grid for the display.
    bins = np.geomspace(50,16000,1025)
    cut = np.searchsorted(hz,bins)
    peaks = np.maximum.reduceat(mag[:cut[-1]],cut[:-1])
    db = np.maximum(-100.,20*np.log10(np.maximum(1.e-10,peaks)))
    return {'wav':b64encode(data).decode('ascii'), 'metrics':measured,
            'spectrum':db.round(2).tolist(),
            'params':values, 'sample_rate':take['sample_rate'],
            'force':float(np.max(take['force'])) if kind=='guitar' else take['meta']['peak_force_n']}


class Player(BaseHTTPRequestHandler):
    def reply(self, code, body, mime='application/json'):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        hosts = {f'{name}:{self.server.server_port}' for name in ('127.0.0.1','localhost')}
        host = self.headers.get('Host')
        origin = self.headers.get('Origin')
        return host in hosts and origin in (None, 'http://' + host)

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {})
        if self.path != '/':
            return self.reply(404, {})
        html = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
        controls = json.dumps(CONTROLS,ensure_ascii=False)
        self.reply(200,html.replace('__CONTROLS__',controls).encode(),'text/html; charset=utf-8')

    def do_POST(self):
        if not self.allowed():
            return self.reply(403,{})
        if self.path != '/render':
            return self.reply(404,{})
        if self.headers.get_content_type()!='application/json':
            return self.reply(415,{})
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 2048:
                return self.reply(413,{})
            request = json.loads(self.rfile.read(size))
            with _solver_lock:
                result = render(request)
            self.reply(200,result)
        except (ValueError, ArithmeticError) as exc:
            self.reply(400,{'error':str(exc)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=0)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Player) as server:
        print(f'ResonantLab  http://127.0.0.1:{server.server_port}/',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    main()
