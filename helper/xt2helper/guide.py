"""The way through: which camera it is, Fujifilm's file, the card, the start with the buttons; first with the write-locked trial build, then with the ordinary one.
It writes to the memory card that the user has confirmed, and to the helper's own folder. It knows of no way to write to a camera.
`ui` shows the screens of screens.py: ask(key, answers) waits for a button, wait(key) only shows, sleep(seconds) and progress(part) belong to a wait. Any of ask, sleep and progress may raise Go."""
import http.client, json, os, ssl, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from . import auto, card, recipe
from .photo import photo
from .recipe import sha
from .screens import EVERYDAY, WHY

NEW = 6                         # so many pictures may be on a card that was just formatted
TRIES = 3
LONG = 45                       # seconds without the card, until the guide says something else

class Go(BaseException):
    """The user goes to the menu or to the trouble page. Comes only where the guide waits, never while a card is written."""
    def __init__(self, to): super().__init__(to); self.to = to

class Stay(urllib.request.HTTPRedirectHandler):
    """No way to another server than the one that was asked."""
    def redirect_request(self, request, fp, code, message, headers, new):
        a, b = urllib.parse.urlsplit(request.full_url), urllib.parse.urlsplit(new)
        if b.scheme != 'https' or a.netloc != b.netloc: raise urllib.error.URLError('sent on to another address')
        return super().redirect_request(request, fp, code, message, headers, new)

def opener(): return urllib.request.build_opener(Stay)

def curl():
    """The system's own curl, where Python may know no certificates: python.org's Python for macOS before the user has run a file of its own, and Windows before it has met that certificate."""
    path = '/usr/bin/curl' if sys.platform == 'darwin' else os.path.join(os.environ.get('SystemRoot', 'C:\\Windows'), 'System32', 'curl.exe') if sys.platform == 'win32' else ''
    return path if os.path.exists(path) else None

def download(url, tell):
    """The bytes at the address, at most one more than the file should have. tell: how far it has come, 0 to 1."""
    try:
        with opener().open(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
            out = bytearray()
            while len(out) <= recipe.UPDATE_SIZE:
                part = r.read(min(1 << 18, recipe.UPDATE_SIZE + 1 - len(out)))
                if not part: break
                out += part; tell(min(1, len(out) / recipe.UPDATE_SIZE))
            return bytes(out)
    except urllib.error.URLError as e:
        other = curl()                          # the sum decides in any case
        if not other or not isinstance(e.reason, ssl.SSLError): raise
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'f')
        done = subprocess.run([other, '-q', '-fsS', '--proto', '=https', '-A', 'Mozilla/5.0', '--max-time', '1800', '--max-filesize', str(recipe.UPDATE_SIZE), '-o', path, url], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if done.returncode: raise OSError(done.stderr.decode('utf-8', 'replace')[:300])
        with open(path, 'rb') as f: return f.read(recipe.UPDATE_SIZE + 1)

class State:
    """mine/state.json: what the user has got to. Nothing about the user or the camera but that it was the right one."""
    def __init__(self, folder):
        self.path, self.facts = os.path.join(folder, 'state.json'), {}
        try:
            with open(self.path, encoding='utf-8') as f: read = json.load(f)
            if isinstance(read, dict): self.facts = read
        except (OSError, ValueError): pass
    def __getitem__(self, name): return self.facts.get(name)
    def __setitem__(self, name, value):
        self.facts[name] = value; os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + '.new', 'w', encoding='utf-8') as f: json.dump(self.facts, f)
        os.replace(self.path + '.new', self.path)

class Guide:
    def __init__(self, ui, system, folder, finder=None, sources=recipe.Sources, clock=time.monotonic):
        self.ui, self.system, self.folder, self.sources, self.clock = ui, system, folder, sources, clock
        self.fetched = os.path.join(folder, 'from-fujifilm')
        self.finder = finder or recipe.Finder([self.fetched, folder])
        self.builds, self.state = recipe.Builds(os.path.join(folder, 'builds')), State(os.path.join(folder, 'mine'))
        self.download, self.want, self.no_camera = download, recipe.UPDATE_SHA, False
        own = os.path.join(folder, 'autostart'); self.auto = auto.Auto(self, own) if os.path.isdir(own) else None

    # --- the ways
    def run(self):
        if not self.writable(): return self.leave('folder', where=self.folder)
        to = 'menu' if self.state['started'] else 'first'
        while to != 'quit':
            self.ui.least = 0
            if self.auto and self.auto.writing() and to != 'dark': to = 'light'              # nothing else before the camera has answered
            try: to = {'first': self.first, 'menu': self.menu, 'trouble': self.trouble}[to]() if to in ('first', 'menu', 'trouble') else self.auto.way(to)
            except Go as go: to = go.to
            to = to or 'menu'
        self.ui.ask('bye', ['quit'])

    def writable(self):
        """Whether the helper's folder takes files: without it nothing would be remembered, and it would stop half way."""
        mine = os.path.join(self.folder, 'mine'); path = os.path.join(mine, 'try')
        try:
            os.makedirs(mine, exist_ok=True)
            with open(path, 'wb') as f: f.write(b'x')
            os.remove(path); return True
        except OSError: return False

    def leave(self, key, **kw):
        """The last screen: no way but out."""
        while True:
            try: self.ui.ask(key, ['quit'], **kw); return
            except Go: pass

    def first(self):
        self.pages('welcome', 'nevers'); self.state['started'] = True
        return self.card('trial')

    def works(self): return self.state['works'] == self.builds.digest('trial')

    def menu(self):
        made = self.state['made'] in self.builds.recipes
        a = self.ui.ask('menu', (['everyday'] if self.works() else ['trial'] + ['works'] * made) + ['start'] * made + ['trouble', 'newer', 'fuji'] + ['trial'] * self.works() + ['auto'] * bool(self.auto and (self.state['ready'] or self.auto.note('agreed'))) + ['quit'])
        if a == 'works': return self.confirmed()
        if a == 'trial': return self.card('trial')
        if a == 'everyday': return self.card('everyday', same=self.ui.ask('which', ['same', 'new']) == 'same')
        if a == 'start': self.ui.least = EVERYDAY if self.state['made'] == 'everyday' else 0; return self.start(self.state['made'])
        if a == 'newer': self.ui.ask('newer', ['menu'], date=self.date())
        if a == 'fuji': self.ui.ask('fuji' if not self.auto or not self.auto.touched() else 'auto.fuji' if self.auto.installed() else 'auto.fuji.maybe', ['menu'])
        return a if a in ('trouble', 'quit', 'auto') else 'menu'

    def date(self):
        try:
            with open(os.path.join(self.folder, 'builds', 'date.txt'), encoding='ascii') as f: return f.read(10)
        except (OSError, UnicodeDecodeError): return '?'

    def card(self, name, same=False):
        """A card with this build, from the empty card to the start. same: one of ours that is in use already."""
        self.ui.least = EVERYDAY if name == 'everyday' else 0
        if not same: self.prepare(name)
        self.make(name)
        return self.start(name)

    def prepare(self, name): self.pages('prepare', *['settings'] * (name == 'trial'), 'format', 'picture')

    def confirmed(self):
        """The trial behaves well: the everyday card, on the same card."""
        self.state['works'] = self.builds.digest('trial')
        return self.card('everyday', same=True)

    def pages(self, *keys, **kw):
        """Screens that are read one after the other, with a way back. Ends with the answer if it was neither."""
        k = 0
        while k < len(keys):
            a = self.ui.ask(keys[k], ['next'] + (['dark'] if keys[k] == 'keys' else []) + (['back'] if k else []), **kw)
            if a not in ('next', 'back'): return a
            k += 1 if a == 'next' else -1

    def start(self, name):
        tries, first = 0, ['slot', 'keys']
        while True:
            a = self.pages(*first) or self.ui.ask('look.' + name, ['yes', 'no', 'dark', 'other', 'back'])
            if a == 'back': first = ['keys']; continue
            if a == 'other': a = self.ui.ask('else', ['other' if name == 'trial' else 'test', 'date', 'back'])
            if a == 'back': first = ['keys']; continue
            if a == 'yes': break
            if a == 'dark': return self.dark()
            if a == 'date': self.ui.ask('date', ['menu']); return 'menu'
            if a in ('other', 'test'): self.ui.ask('notest' if a == 'other' else 'stilltest', ['next']); return self.card(name, same=True)
            tries += 1
            if tries == TRIES:
                a = self.ui.ask('never', ['again', 'other', 'menu'])
                if a == 'other': return self.card(name)
                if a == 'menu': return 'menu'
                tries = 0
            else: self.ui.ask('normal', ['next'])
            first = ['battery', 'keys']
        if name == 'everyday': self.state['ready'] = True; self.ui.ask('finished', ['menu']); return 'menu'
        return self.confirmed() if self.ui.ask('works', ['menu', 'everyday']) == 'everyday' else 'menu'

    def trouble(self):
        a = self.ui.ask('trouble', ['dark', 'no', 'date', 'back'])
        if a == 'dark': return self.dark()
        if a == 'date': self.ui.ask('date', ['menu'])
        if a == 'no' and self.state['made'] in self.builds.recipes: self.ui.ask('normal', ['next']); self.pages('battery'); return self.start(self.state['made'])
        if a == 'no': return self.card('trial')
        return 'menu'

    def dark(self):
        if self.auto:                           # this folder may be new, and the camera not: only the user knows
            if not self.auto.touched() and self.ui.ask('auto.ever', ['never', 'maybe']) == 'maybe': self.auto.note('ever', True); return 'dark.any'
            if self.auto.touched(): return 'dark'
        self.pages('dark.battery', 'dark.card')
        if self.ui.ask('dark.on', ['yes', 'no']) == 'no' and self.ui.ask('dark.still', ['yes', 'no']) == 'no': self.ui.ask('dark.stop', ['menu']); return 'menu'
        if self.ui.ask('dark.good', ['again', 'menu']) == 'menu': return 'menu'
        return self.card(self.state['made'] if self.works() and self.state['made'] in self.builds.recipes else 'trial')

    # --- Fujifilm's file
    def update(self, ask=True):
        """Makes the files possible. ask=False: only if Fujifilm's file is on this computer already."""
        if self.builds.sources: return True
        data, wrong = self.finder.look()
        if not data:
            if not ask: return False
            key, kw = 'update.ask', {}
            while not data and self.ui.ask(key, ['fetch', 'self'], **kw) == 'fetch':
                try: data = self.fetch()
                except (OSError, http.client.HTTPException) as e: key, kw = 'update.failed', {'what': e}
            if not data: data = self.own(wrong)
        self.ui.wait('preparing'); self.builds.sources = self.sources(data)
        return True

    def fetch(self):
        """From Fujifilm's server into a folder of its own; only the right file is kept."""
        self.ui.wait('update.busy'); data = self.download(recipe.UPDATE_URL, self.ui.progress)
        if sha(data) != self.want: raise OSError('the file is not the one that was expected')
        try:                                    # kept for the next time; without it, it is fetched again
            os.makedirs(self.fetched, exist_ok=True); to = os.path.join(self.fetched, recipe.UPDATE_NAME)
            with open(to + '.part', 'wb') as f: f.write(data)
            os.replace(to + '.part', to)
        except OSError: pass
        return data

    def own(self, known):
        """The user fetches it. It is noticed when it comes, and so is a wrong one."""
        def show(): self.ui.wait('update.wrong', files='\n'.join(known)) if known else self.ui.wait('update.self', folder=self.folder)
        show()
        while True:
            self.ui.sleep(2); data, wrong = self.finder.look()
            if data: return data
            if wrong != known: known = wrong; show()

    # --- the card
    def insert(self):
        """Waits for a card, asks if it is the right one, and gives it back mounted, with a form that the camera starts from."""
        declined, since, helped = [], self.clock(), False
        self.ui.wait('card.in')
        while True:
            there = self.system.drives(); declined = [w for w in declined if any(w == d.where() for d in there)]
            new = [d for d in there if d.where() not in declined]
            if not new:
                if not helped and self.clock() - since > LONG: helped = True; self.ui.wait('card.help')
                self.ui.sleep(1); continue
            answer = self.ui.ask('card.which', [(d.key, d.text()) for d in new] + ['none'])
            if answer == 'none': declined += [d.where() for d in new]; self.ui.wait('card.help'); helped = True; continue
            one = next(d for d in new if d.key == answer)
            if not self.there(one): self.ui.wait('card.in'); continue                       # taken out while the user was reading
            if one.readonly: self.ui.ask('card.readonly', ['next'])
            elif not one.single: self.format(one, 'parts')
            elif one.fs != 'FAT32': self.format(one, 'fs', fs=one.fs or '?')
            elif not self.root(one): self.ui.ask('card.mount', ['next']); continue
            else: return one
            self.out(one); self.ui.wait('card.in'); since = self.clock()

    def there(self, one): return any(d.where() == one.where() for d in self.system.drives())

    def root(self, one):
        """Where the card is mounted; mounts it if need be. Keeps drive.root right."""
        for again in range(2):
            for d in self.system.drives():
                if d.where() == one.where() and d.root and os.path.isdir(d.root): one.root = d.root; return d.root
            if not again: self.system.mount(one)
        return None

    def out(self, one, key='card.out', **kw):
        """Unmounts, and waits until the card is out of the computer."""
        if not self.there(one): return
        self.ui.wait(*[key] if self.system.unmount(one) else ['card.eject'], **kw)
        while self.there(one): self.ui.sleep(1)

    def format(self, one, why, **kw):
        """The card has to be formatted in the camera. The user is led there."""
        if self.no_camera: self.ui.ask('auto.dark.card', ['next']); self.out(one); return
        self.ui.ask('card.format', ['next'], why=tuple(t.format(**kw) for t in WHY[why])); self.out(one); self.pages('format', 'picture')

    def good(self, one):
        """Whether our files may go on this card: from an X-T2 with 4.41, and nothing on it but its pictures and what is ours."""
        keep = self.auto and self.auto.keeps(one)
        if keep == 'other': return False
        if keep: raise Go(keep)
        ours, pictures, foreign = card.sort(one.root, self.builds)
        if foreign: self.format(one, 'foreign'); return False
        if not ours and len(pictures) > NEW: self.format(one, 'pictures'); return False
        facts = None
        for name in sorted((n for n in pictures if n.upper().endswith('.JPG')), key=lambda n: n.upper(), reverse=True):
            try: facts = photo(card.read(one.root, name)); break
            except recipe.Bad: continue
        if not facts:
            if ours and self.state['camera']: return True
            self.out(one); self.ui.ask('photo.none', ['next']); return False
        if facts['make'] != 'FUJIFILM' or facts['model'] != 'X-T2': stop = 'stop.model', {'camera': f"{facts['make'] or '?'} {facts['model'] or '?'}"}
        elif facts['firmware'] != '4.41': stop = 'stop.firmware', {'firmware': facts['firmware'] or '?'}
        else: self.state['camera'] = True; return True
        self.system.unmount(one); self.ui.ask(stop[0], ['menu'], **stop[1]); raise Go('menu')

    def make(self, name):
        """This build on a card, read back after an unmount; the card is out of the computer when this returns."""
        self.update(ask=False); self.loose = False
        try: self.written(name)
        except Go:
            if self.loose: self.state['made'] = None; self.ui.ask('card.unread', ['next'])
            raise

    def written(self, name):
        """loose: something was written to a card that has not been read back since."""
        one, gone = None, 0
        while True:
            if not one: one = self.insert()
            try:
                if not self.good(one): one = None; continue
                if not self.builds.sources:
                    self.update()
                    if not self.root(one): one = None; continue
                    continue                                    # it may have been changed for another meanwhile: looked at afresh
                self.ui.wait('card.writing'); files = self.builds.files(name)
                before, self.loose = self.loose, True; card.write(one.root, self.builds, files)
                if not (self.system.unmount(one) and self.root(one)) and not self.again(one): one = None; continue         # so that it is read from the card and not from the computer's memory
                card.check(one.root, self.builds, files)
            except card.Foreign: self.loose = before; continue
            except card.Full: self.loose = before; self.ui.ask('card.full', ['next']); self.root(one); continue
            except card.Gone as e:
                gone += 1
                if gone % 2 and self.root(one): continue        # once more by itself, before the user has to do anything
                self.ui.ask('card.gone', ['next'], what=e); one = None; continue
            self.loose = False; self.state['made'] = name; self.out(one, 'card.out.' + name); return

    def again(self, one):
        """The computer does not let go of the card: the user takes it out and puts it in again. False if it does not come back: some computers then call it something else."""
        self.ui.wait('card.again')
        while self.there(one): self.ui.sleep(1)
        since = self.clock()
        while not self.there(one) or not self.root(one):
            if self.clock() - since > LONG: return False
            self.ui.sleep(1)
        return True
