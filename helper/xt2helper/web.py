"""The guide in the browser: a page that this computer serves to itself only. The guide runs in its own thread and never knows about the page: reloading or closing it loses nothing.
Every question has a number, and only an answer with that number counts. Only 127.0.0.1, only with the key in the address, only with the right Host and Origin."""
import hmac, http.server, json, os, secrets, threading, time, urllib.parse
from . import screens
from .guide import Go

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page')
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}
FILES = ('page.html', 'page.js', 'page.css', 'draw.js')
BUSY = ('card.writing', 'preparing', 'auto.saving')                                # nothing leads away from these

class Web:
    least, track, hold, dark = 0, False, False, False                # the guide sets them. hold: a card that writes to the camera may be in it. dark: there is a way for a dark camera that is more than taking the card out
    EARLY = 0.4                                                     # seconds in which an answer to a new question is taken for a second click on the last one
    def __init__(self, language=None, frame=None):
        """language: 0 Norwegian, 1 English, None: as the browser. frame: the only address that may show this page inside its own (for try/)."""
        self.language, self.frame, self.token = language, frame, secrets.token_urlsafe(32)
        self.change, self.version, self.seen, self.number = threading.Condition(), 0, 0, 0
        self.key, self.kw, self.answers, self.part, self.reply, self.to, self.ended, self.asked = None, {}, (), None, None, None, False, 0

    # --- what the guide uses
    def show(self, key, answers, kw):
        self.key, self.kw, self.answers, self.part, self.reply = key, kw, answers, None, None; self.tell()

    def left(self):
        if self.to: to, self.to = self.to, None; self.answers = (); self.tell(); raise Go(to)

    def ask(self, key, answers, **kw):
        """Shows a screen with its buttons, and waits for one of them, however long."""
        with self.change:
            self.left(); self.number += 1; self.asked = time.monotonic(); self.show(key, answers, kw)
            while self.reply is None: self.change.wait(1); self.left()
            a = self.answers[self.reply]; self.answers = (); self.tell()
            return a[0] if isinstance(a, tuple) else a

    def wait(self, key, **kw):
        with self.change: self.show(key, (), kw)

    def progress(self, part):
        with self.change:
            self.left()
            if int(part * 100) != self.part: self.part = int(part * 100); self.tell()

    def sleep(self, seconds):
        end = time.monotonic() + seconds
        with self.change:
            while not self.to and time.monotonic() < end: self.change.wait(max(0.01, end - time.monotonic()))
            self.left()

    # --- what the page sends
    def answer(self, n, a, text=None):
        """False if it is not an answer to the question that stands there now, or if the word that it asks for was not typed."""
        with self.change:
            if not self.answers or self.reply is not None or type(n) is not int or n != self.number or type(a) is not int or not 0 <= a < len(self.answers) or time.monotonic() - self.asked < self.EARLY: return False
            if not screens.typed(self.key, self.answers[a], text): return False
            self.reply = a; self.change.notify_all(); return True

    def go(self, to):
        with self.change:
            if to not in (['dark'] if self.dark else []) + ([] if self.hold else ['menu', 'trouble']) or self.key in BUSY or self.ended: return False
            self.to = to; self.change.notify_all(); return True

    def other(self):
        with self.change: self.language = 1 - (self.language or 0); self.tell()

    # --- the screen
    def tell(self): self.version += 1; self.change.notify_all()

    def end(self):
        with self.change: self.ended = True; self.tell()

    def state(self):
        lang = self.language or 0; text = lambda d: {k: v[lang] for k, v in d.items()}
        return {'v': self.version, 'n': self.number, 'language': lang, 'words': text(screens.WORDS), 'steps': [s[lang] for s in (screens.autoscreens.STEPS if self.track else screens.STEPS)], 'hold': self.hold, 'dark': self.dark, 'foot': [f[lang] for f in (screens.autoscreens.FOOT[:1] + screens.FOOT[1:] if self.track else screens.FOOT)], 'progress': self.part, 'busy': self.key in BUSY,
                'end': self.ended, 'open': bool(self.answers) and self.reply is None, 'screen': screens.fill(self.key, lang, self.kw, self.answers, self.least, self.track) if self.key else None}

    def wait_state(self, v, accept, seconds=20):
        with self.change:
            if self.language is None: self.language = 0 if accept.lower().lstrip()[:2] in ('no', 'nb', 'nn') else 1
            end = time.monotonic() + seconds
            while self.version == v and time.monotonic() < end: self.change.wait(1)
            self.seen = self.version
            return json.dumps(self.state()).encode()

    # --- the server
    def start(self):
        """Serves the page from now on; returns its address."""
        self.server = Server(self); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.2}, daemon=True).start()
        return f'http://127.0.0.1:{self.port}/{self.token}/'
    def close(self): self.server.shutdown(); self.server.server_close()
    def finish(self):
        """After end(): gives the page a moment to see it."""
        for _ in range(30):
            if self.seen == self.version: break
            time.sleep(0.1)
        time.sleep(0.2); self.close()

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, ui, handler=None): self.ui = ui; super().__init__(('127.0.0.1', 0), handler or Handler)
    def handle_error(self, request, address): pass                  # a page that was closed while it waited

class Handler(http.server.BaseHTTPRequestHandler):
    server_version, sys_version, timeout = 'xt2', '', 60
    def log_message(self, *a): pass
    def send(self, status, body=b'', kind='text/plain'):
        self.send_response(status)
        frame = self.server.ui.frame or "'none'"
        for k, v in (('Content-Type', kind + '; charset=utf-8'), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'same-origin'), ('Cross-Origin-Resource-Policy', 'same-origin'),
                     ('Content-Security-Policy', f"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors {frame}")): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def allowed(self, post):
        """The rest of the path after the key, or None."""
        here = f'127.0.0.1:{self.server.server_address[1]}'; origin = self.headers.get('Origin')
        if self.headers.get('Host') != here or (origin != 'http://' + here if post or origin is not None else False): return None
        token, slash, rest = urllib.parse.urlsplit(self.path).path[1:].partition('/')
        return rest if slash and hmac.compare_digest(token.encode(), self.server.ui.token.encode()) else None
    def file(self, name):
        with open(os.path.join(HERE, name), 'rb') as f: self.send(200, f.read(), TYPES[os.path.splitext(name)[1]])
    def do_GET(self):
        rest = self.allowed(False)
        if rest is None: return self.send(403)
        if rest == 'state':
            try: v = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('v', ['-1'])[0])
            except ValueError: v = -1
            return self.send(200, self.server.ui.wait_state(v, self.headers.get('Accept-Language') or ''), 'application/json')
        name = rest or 'page.html'
        if name in FILES: self.file(name)
        else: self.send(404)
    def body(self):
        """The JSON object of a POST that is allowed; answers by itself and gives None otherwise."""
        try: size = int(self.headers.get('Content-Length', ''))
        except ValueError: size = -1
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json' or not 0 <= size <= 65536: self.close_connection = True; self.send(403); return None
        try: said = json.loads(self.rfile.read(size))
        except ValueError: said = None
        if not isinstance(said, dict): self.send(400); return None
        return said
    def do_POST(self):
        rest = self.allowed(True)
        if rest is None: self.close_connection = True; return self.send(403)
        said = self.body()
        if said is None: return
        if rest == 'answer': self.send(200 if self.server.ui.answer(said.get('n'), said.get('a'), said.get('word')) else 409)
        elif rest == 'go': self.send(200 if self.server.ui.go(said.get('to')) else 409)
        elif rest == 'language': self.server.ui.other(); self.send(200)
        else: self.send(404)
