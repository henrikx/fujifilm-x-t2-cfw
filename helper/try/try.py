#!/usr/bin/env python3
"""The real helper out of the finished zip, beside a pretend camera, on one page in the browser: click the camera's parts and move the card. No real drive is seen, nothing real is written to.
  python3 helper/make_helper.py; python3 helper/try/try.py [--update FWUP0010.DAT] [--address] [--model X-T3] [--firmware 4.40] [--freezes] [--state SD-ON|SDOFF|HALF|OTHER] [--other-rom] [--one-card] [--zip ZIP]
--update: is found in Downloads, as if fetched before. Without it the helper asks to fetch it. --one-card: there is no other card to take. --address: opens nothing. Ctrl+C ends it; everything is in a folder of its own that is deleted then."""
import argparse, json, os, shutil, sys, tempfile, threading, webbrowser, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ZIP = os.path.join(HERE, '..', '..', 'work', 'helper', 'xt2-helper.zip')

def begin(to, model='X-T2', firmware='4.41', freezes=False, update=None, state='STOCK', rom=True, zip=ZIP, one=False):
    """Unpacks the zip there, and gives (helper, the pretend camera's page, its address)."""
    with zipfile.ZipFile(zip) as z: z.extractall(to)
    home = os.path.join(to, 'home'); os.makedirs(os.path.join(home, 'Downloads')); os.environ['HOME'] = os.environ['USERPROFILE'] = home
    if update: shutil.copy(update, os.path.join(home, 'Downloads', 'FWUP0010.DAT'))
    sys.dont_write_bytecode = True; sys.path[:0] = [os.path.join(to, 'xt2-helper'), HERE]
    import helper, camera
    from xt2helper import drives, recipe, web
    builds = recipe.Builds(os.path.join(to, 'xt2-helper', 'builds')); cards = recipe.Cards(os.path.join(to, 'xt2-helper', 'autostart'), builds); stock = b''
    if update:
        with open(update, 'rb') as f: stock = recipe.Sources(f.read())['flash']
    c = camera.Camera(to, builds, model, firmware, freezes, cards, stock, state, rom, one); drives.system = lambda: c

    class Side:
        """The camera's page: `state` and `do`, behind the same door as the helper's own."""
        frame, guide, held = None, '', set()
        def __init__(self): self.lock, self.token = threading.RLock(), web.secrets.token_urlsafe(32)
        def start(self):
            self.server = web.Server(self, Handler); self.port = self.server.server_address[1]; threading.Thread(target=self.server.serve_forever, daemon=True).start()
            return f'http://127.0.0.1:{self.port}/{self.token}/'
        def state(self):
            with self.lock: return {'on': c.on, 'ready': c.ready(), 'place': c.place, 'note': c.note, 'held': sorted(self.held), 'guide': self.guide, 'light': c.light(), 'wrote': c.wrote, 'menu': c.menu(), 'list': {'trial': 'test', 'everyday': 'ultra'}.get(c.running, 'no-ultra')}
        def do(self, what, a=None):
            with self.lock:
                if what == 'switch': c.switch(self.held); self.held.clear()
                elif what in ('dial', 'fn1'): self.held ^= set() if c.on else {what}
                elif what == 'battery': c.battery(); self.held.clear()
                elif what == 'shutter': c.shoot()
                elif what == 'format': c.format()
                elif what == 'change': c.change()
                elif what == 'card' and a in ('computer', 'camera', 'table'): c.move(a)
                else: return False
                return True

    class Handler(web.Handler):
        def file(self, name):
            with open(os.path.join(HERE if name.startswith('camera.') else web.HERE, name), 'rb') as f: self.send(200, f.read(), web.TYPES[os.path.splitext(name)[1]])
        def send(self, status, body=b'', kind='text/plain'):
            self.send_response(status)
            for k, v in (('Content-Type', kind + '; charset=utf-8'), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-src http://127.0.0.1:*; frame-ancestors 'none'")): self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            rest = self.allowed(False)
            if rest is None: self.send(403)
            elif rest == 'state': self.send(200, json.dumps(self.server.ui.state()).encode(), 'application/json')
            elif rest in ('', 'camera.js', 'camera.css', 'page.css', 'draw.js'): self.file(rest or 'camera.html')
            else: self.send(404)
        def do_POST(self):
            if self.allowed(True) != 'do': self.close_connection = True; return self.send(403)
            said = self.body()
            if said is not None: self.send(200 if self.server.ui.do(said.get('do'), said.get('a')) else 400)
    side = Side(); return helper, side, side.start()

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('--update'); p.add_argument('--address', action='store_true'); p.add_argument('--model', default='X-T2'); p.add_argument('--firmware', default='4.41'); p.add_argument('--freezes', action='store_true'); p.add_argument('--state', default='STOCK'); p.add_argument('--other-rom', action='store_true'); p.add_argument('--one-card', action='store_true'); p.add_argument('--zip', default=ZIP); a = p.parse_args()
    with tempfile.TemporaryDirectory(prefix='xt2-try-') as to:
        helper, side, address = begin(to, a.model, a.firmware, a.freezes, a.update, a.state, not a.other_rom, a.zip, a.one_card)
        def show(guide):
            side.guide = guide; print(f'\nPRETEND camera and the real helper on one page:\n\n  {address}\n', flush=True)
            if not a.address: webbrowser.open(address)
        code = helper.in_browser(frame=f'http://127.0.0.1:{side.port}', show=show)
    sys.exit(code)
