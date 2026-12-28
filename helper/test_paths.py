#!/usr/bin/env python3
"""Every way through the automatic start (auto.py), against a model of the true camera and of the user: python3 helper/test_paths.py [-v]
A search, not chance: from each screen every answer that the user could give is followed once, for every state of the camera, the helper's notes and the place in its code. The real guide.py, auto.py, ledger.py and the texts run; the card, the files on it and the copy of the flash are pretended.
The camera: what is in flash, whether it starts by itself, only with Fn1, only with the rescue card or not at all, what the card in it does now. The user answers truly, where there are several true answers with each of them; once in a way one answer is wrong (`wrong`), or (in TWO: and) one thing goes wrong in the camera (`mishap`): the battery is flat at any moment, a card does not start, a write is refused, fails, hangs or is cut off, a reading fails.
Not in it: two wrong answers, two cameras, cards that are mixed up by who has two, pictures without a serial number, a copy that is not good, another boot ROM; those are in test_helper.py. Of the ordinary part, only its menu and its help for a dark camera.
One card or two (`single`): with one, the rescue card is gone (`kept`) as soon as another card is made; the user may say the wrong number once.
What must hold is in `Walk.screen` and `Walk.ends`; what a screen says, in CLAIMS."""
import collections, functools, gc, json, multiprocessing, os, re, shutil, sys, tempfile, types, unittest
from test_helper import AutoCase, Case, AutoUser, exif, result
from xt2helper import auto, card, guide, ledger, proof, screens

SHOT, ONE = exif(serial='61A12345'), types.SimpleNamespace(root='/pretend', text=lambda: '')
CAMERA, WRITERS = auto.photo(SHOT)['camera'], ('install', 'remove')

class World:
    """The true camera. run: what it runs now, None is off or dark. phase: of the card in it. hand: the card made last. norm: how the last start without buttons went. single: the user has one card. kept: there is a rescue card."""
    START = dict(flash='STOCK', health='ok', flat=False, run=None, phase='', then='', card=None, hand=None, english=True, foreign=False, colour=True, copies=1, norm=None, fn1=None, saved=None, result='', saw='', wrong=0, mishap=0, chose=False, read=0, removes=False, always=False, single=False, kept=False)
    def __init__(self, **k): self.__dict__.update(self.START, **k)
    def copy(self): w = World.__new__(World); w.__dict__ = self.__dict__.copy(); return w
    def key(self): return tuple(self.__dict__.values())
    def writing(self): return self.phase in ('writing', 'hang') and self.run in WRITERS
    def light(self):
        if self.run is None or self.phase in ('', 'idle'): return 'none'
        if self.writing(): return 'orange'
        return self.phase
    def bad(self): return self.health if self.flash == 'SD-ON' or self.health == 'dead' or self.always else 'ok'
    def off(self):
        if self.writing(): self.flash = 'HALF'
        self.run, self.phase, self.then = None, '', ''
    def start(self):
        """Without holding anything."""
        self.off(); bad = self.bad(); ok = not self.flat and bad not in ('fn1', 'rescue', 'dead'); self.norm = ok
        if ok: self.run, self.fn1, self.saved = 'daily' if self.card == 'daily' and self.flash == 'SD-ON' and bad != 'silent' else 'fuji', None, None
    def start_fn1(self):
        self.off(); ok = not self.flat and self.bad() not in ('rescue', 'dead'); self.fn1 = self.fn1 or ok
        if ok: self.run = 'fuji'
    def buttons(self, how='ok'):
        self.off(); name = self.card
        if self.flat or self.bad() == 'dead': return
        if how == 'never' or name in (None, 'ordinary', 'clean'):
            self.run = 'fuji' if self.bad() not in ('fn1', 'rescue') else None; return
        self.run = name
        if name == 'rescue': self.saved = True
        if name == 'backup': self.phase, self.then = 'orange_blink', 'green_slow'
        if name == 'check': self.result = 'READ?' if how == 'READ?' or self.read else self.flash; self.read = max(0, self.read - 1); self.phase = auto.LIGHT[self.result]
        if name in WRITERS:
            self.english = not self.foreign; goes = self.flash in (('STOCK', 'HALF', 'SD-ON') if name == 'install' else ('SD-ON', 'HALF'))
            if how == 'low': self.phase = 'green_red'
            elif how == 'refused' or not goes: self.phase = 'red'
            else: self.phase, self.then = 'idle' if how == 'lazy' else 'writing', 'red_blink' if how == 'error' else {'install': 'green', 'remove': 'green_gap'}[name]
            if how == 'hang': self.phase = 'hang'
            if how == 'quick': self.tick()
            if how == 'cut': self.off(); self.flat = True
    def tick(self):
        """Half a minute or more."""
        if self.run is None: return
        if self.phase == 'idle': self.phase = 'writing'
        elif self.phase == 'orange_blink': self.phase = self.then
        elif self.phase == 'writing':
            self.phase = self.then; self.flash = 'HALF' if self.then == 'red_blink' else {'install': 'SD-ON', 'remove': 'SDOFF'}[self.run]
    def rest(self):
        """At the menu, with nothing that writes in the camera: switched off, and the card out."""
        if self.run in WRITERS or self.run == 'frozen' or self.card in WRITERS: return
        self.off(); self.card = self.hand = None; self.saw = ''
    def forget(self, key, dark):
        """What no screen from here on asks for: so that the same is not walked through again."""
        if self.norm is None or self.norm and key not in ('auto.dark.fine', 'dark.good') or self.norm is False and not dark and not key.startswith(('auto.dark.', 'slot', 'auto.keys', 'auto.again', 'card.', 'auto.out')): self.norm = self.fn1 = self.saved = None
        if self.result != 'READ?' and self.card != 'check' or not key.startswith(('auto.light', 'auto.press', 'auto.again', 'auto.starts', 'auto.shot', 'auto.keys', 'auto.noresult', 'auto.unread', 'auto.bar', 'card.')): self.result = ''
        if self.run == 'fuji' and not key.startswith(('auto.light', 'auto.read.', 'auto.press', 'auto.s', 'auto.hang', 'auto.keys', 'auto.dark.fine', 'dark.good', 'auto.daily', 'auto.idle', 'auto.english', 'auto.rescue.look')): self.run = None
        if self.run is None and self.card not in WRITERS + (None, 'ordinary') and not key.startswith(('auto.keys', 'auto.again', 'auto.light', 'auto.press', 'auto.on', 'auto.daily', 'auto.rescue.look', 'auto.dark.back', 'slot')): self.card = None
    def goes_flat(self): self.off(); self.flat = True

# --- what a screen makes the user do, and which answers are then true
LETTERS = {'green': 'good', 'green_gap': 'good', 'red': 'refused', 'red_blink': 'error', 'green_red': 'battery'}
STEADY = {'green', 'orange', 'red'}
@functools.lru_cache(None)
def says_off(text):
    """Whether a text tells the user to switch off or to take the battery or the card out."""
    text = ' '.join(s for s in re.split(r'(?<=[.!?:]) ', text) if not re.search(r"don't|never", s, re.I))
    return bool(re.search(r'switch (it )?off|battery (is )?out|take (out )?the (battery|card)|card out|put it in the computer|card into the computer', text, re.I))
@functools.lru_cache(None)
def says_charge(text): return bool(re.search(r'fully charged|quite full|full battery|charge the battery|charge it fully', text, re.I))
SAID = {}
def said(key, name, kw, answers):
    if (key, name) not in SAID: s = screens.fill(key, 1, kw, answers); SAID[key, name] = ' '.join([s['head']] + [x['t'] for x in s['lines']])
    return SAID[key, name]
def acts(key, w):
    """[(the world after what the screen asks for, what it cost)]: more than one where the camera may do this or that."""
    v = w.copy(); more = []
    if key == 'slot' and w.writing(): pass                  # it is in there
    elif key == 'slot': v.off(); v.card, v.hand = v.hand or v.card, None
    elif key == 'auto.keys':
        hows = {'install': ['refused', 'low', 'error', 'hang', 'cut'], 'remove': ['error', 'cut'], 'check': ['READ?'], 'backup': []}.get(w.card, []) + ['never']
        if w.flat or w.mishap: hows = []
        if w.card in WRITERS and not w.flat: more += [(w.copy(), 'quick', 0), (w.copy(), 'lazy', 0)]
        more = [(x, how, c) for x, how, c in more + [(w.copy(), how, 1) for how in hows]]
        for x, how, c in more: x.buttons(how); x.mishap += c
        v.buttons(); more = [x for x, _, _ in more]
    elif key == 'auto.english': v.english = True
    elif key in ('auto.starts', 'auto.dark.plain', 'dark.on', 'dark.still', 'auto.still', 'auto.five'): v.card = None; v.start()
    elif key == 'auto.dark.fn1': v.card = None; v.start_fn1()
    elif key == 'auto.ordinary': v.card = 'clean'; v.start()
    elif key == 'auto.on': v.start()
    elif key in ('auto.dark.out', 'auto.wentoff', 'auto.install.done', 'auto.refused', 'auto.failed', 'auto.low', 'auto.idle', 'dark.battery', 'dark.card', 'auto.off', 'auto.shot', 'auto.rescue.photo'): v.off(); v.card = None
    elif key in ('auto.again', 'auto.daily.no', 'auto.backup.empty', 'auto.backup.bad'): v.off()
    elif key == 'auto.rescue.look': v.english = True
    return [v] + more
def truth(key, answers, w):
    """The answers that are true. Where the user only chooses: all of them."""
    lit = w.run is not None and w.run != 'frozen'; such = w.run in WRITERS or w.run is None and w.card in WRITERS and w.flat; yes = lambda it: {'yes'} if it else {'no'}
    if key == 'menu': return {'trouble', 'quit'} | (set() if such else {'auto', 'fuji'})           # who has just started a card that writes, from another folder, does not begin on something else here
    if key == 'trouble': return {'back'} if lit and not w.writing() else {'dark', 'back'}          # the button says dark or frozen, and a card that writes shows nothing that moves
    if key == 'auto.menu': return set(answers) - ({'already'} if w.flash == 'STOCK' else set()) - ({'remove'} if not w.removes else set())
    if key == 'auto.have': return {'new'} if w.flash == 'STOCK' else {'new', 'already'}
    if key == 'auto.rescue': return {'one' if w.single else 'next'}
    if key in ('auto.isrescue', 'auto.isrescue.any', 'auto.rescue.gone'): return {'one'} if w.single else {'next'}
    if key in ('auto.have.rescue', 'auto.dark.rescue', 'auto.dark.rescue.one') and w.single and not w.kept: return {'make'}
    if key == 'auto.ever': return {'maybe'} if w.flash != 'STOCK' or such else {'never', 'maybe'}
    if key == 'auto.dark.which': return {'maybe'} if such else {'no', 'maybe'}
    if key == 'auto.dark.orange': return yes(w.light() == 'orange')
    if key == 'auto.dark.light': return {'light'} if w.light() != 'none' else {'no'}
    if key.startswith('auto.light.'):
        a = w.light(); out = STEADY if not w.colour and a in STEADY else {a}
        return out | ({'notyet'} if not such else set())
    if key.startswith('auto.read.'):
        if w.writing() or w.run in (None, 'frozen'): return {'dead'}
        return {LETTERS[w.phase]} if w.run in WRITERS and w.phase in LETTERS and w.english else {'plain'}
    if key == 'auto.sure': return yes(w.light() == 'none')
    if key == 'auto.sure.notyet': return yes(not such)
    if key == 'auto.hang' or key == 'auto.hang.any': return ({'light'} if w.light() not in ('none', w.saw) else set()) | ({'opens'} if not w.writing() and w.run not in (None, 'frozen') else set()) | ({'off'} if w.run is None else set()) | ({'notyet'} if not such else set())
    if key in ('auto.screen', 'auto.dark.back', 'auto.starts', 'auto.dark.plain', 'dark.on', 'dark.still', 'auto.still', 'auto.five', 'auto.dark.fn1', 'auto.ordinary'): return yes(lit)
    if key == 'auto.rescue.look': return yes(w.run == 'rescue')
    if key == 'auto.daily': return {'yes'} if w.run == 'daily' else {'no'} if w.run else {'dark'}
    if key == 'dark.good': return {'menu'}                          # the other goes on to the card with the buttons, which is not of this part
    return set(answers)

# --- what a screen says of the camera that must be so, when every answer was true
only = lambda w: w.norm is False and not w.flat
CLAIMS = {
    'auto.hang': lambda w: w.writing() or w.run is None, 'auto.hang.any': lambda w: True,
    'auto.stock': lambda w: w.flash == 'STOCK', 'auto.clean': lambda w: w.flash == 'STOCK', 'auto.half': lambda w: w.flash == 'HALF', 'auto.half.remove': lambda w: w.flash == 'HALF', 'auto.half.dark': lambda w: w.flash == 'HALF' and only(w),
    'auto.installed': lambda w: w.flash == 'SD-ON', 'auto.installed.before': lambda w: w.flash == 'SD-ON', 'auto.install.done': lambda w: w.flash == {'install': 'SD-ON', 'remove': 'SDOFF'}.get(w.run), 'auto.is.removed': lambda w: w.flash == 'SDOFF', 'auto.bar.removed': lambda w: w.flash == 'SDOFF',
    'auto.half.nocopy': lambda w: w.flash == 'HALF', 'auto.idle': lambda w: not w.writing() and w.phase in ('', 'idle'), 'auto.english': lambda w: not w.writing(),
    'auto.bar.unknown': lambda w: False, 'auto.bar.unread': lambda w: w.result == 'READ?', 'auto.unread': lambda w: w.result == 'READ?', 'auto.once': lambda w: w.flash != 'SD-ON', 'auto.never': lambda w: w.card not in WRITERS, 'auto.remove.nothing': lambda w: w.flash == 'STOCK', 'auto.remove.failed': lambda w: w.flash != 'SDOFF',
    'auto.failed': lambda w: w.phase == 'red_blink', 'auto.refused': lambda w: w.phase == 'red', 'auto.low': lambda w: w.phase == 'green_red', 'auto.wentoff': lambda w: w.run is None,
    'auto.dark.fine': lambda w: w.norm is True, 'auto.dark.saved': lambda w: w.saved is True and w.run == 'rescue', 'auto.dark.stop': lambda w: w.run != 'rescue',
    'auto.only.fn1': lambda w: only(w) and w.fn1 is True, 'auto.only.rescue': lambda w: only(w) and w.saved is True and w.flash != 'STOCK', 'auto.bar.dark': lambda w: only(w) and w.flash == 'STOCK',
    'auto.daily.no': lambda w: w.run == 'fuji', 'auto.done': lambda w: w.run == 'daily', 'auto.fuji': lambda w: w.flash == 'SD-ON', 'dark.good': lambda w: w.run == 'fuji', 'dark.stop': lambda w: w.run is None}
# the right ends: a good camera gets its everyday card, or stays as the user wants it; for each fault, the screen that says so and what to do
ENDS = {'ok': {'auto.done', 'auto.bar.removed', 'auto.half.nocopy'}, 'fn1': {'auto.only.fn1', 'auto.bar.removed'}, 'rescue': {'auto.only.rescue', 'auto.bar.removed'}, 'dead': {'auto.dark.stop', 'dark.stop', 'auto.bar.removed'}, 'silent': {'auto.daily.never', 'auto.bar.removed'}}

STALE = 'a', 'said', 'shot', 'data', 'new', 'kb', 'folder'                     # variables whose value nothing asks for after the next screen
class Stop(BaseException): pass
class Closed(BaseException): pass

class Walk:
    """One truth, all ways. A node is a screen with all that decides what comes after it; it is reached again by playing the answers since the last turn of guide.run."""
    track = dark = False
    def __init__(self, name, folder, budget, late=False, notes=(), **truth_):
        self.notes = dict(notes)
        self.late = late             # nothing goes wrong before the first card that writes: another walk has that
        self.name, self.budget, self.found, self.nodes, self.edges, self.keys = name, budget, {}, {}, collections.defaultdict(set), set()
        self.hold = False; self.g = guide.Guide(self, None, folder); self.a = self.g.auto; self.L = self.a.ledger; self.mine = self.a.mine; os.makedirs(self.mine, exist_ok=True); self.pretend(); self.first = World(**truth_)
    # --- the ends of the program that are pretended
    def pretend(self):
        g, a = self.g, self.a; self.L.save = lambda: None; sums = {}; self.L.digest = lambda path: sums.get(path) or sums.setdefault(path, ledger.digest(os.path.join(self.mine, path)));          # a file here always has the same in it
        facts = collections.defaultdict(lambda: None); g.state = facts; g.writable = lambda: True; g.date = lambda: '-'
        a.source = lambda: a.cards.__dict__.update(sources={'flash': b''}); a.cards.files = lambda name: {'name': name}
        def may_use(one, name, dark, same=False):                          # of the one card; before the rescue card who said two has formatted it, so that it is not known for the first
            if not self.w.single or not self.w.kept or name == 'rescue' or a.spare(): return True
            a.g.out(one); return False
        a.may_use = may_use
        def insert(): self.wait('card.in'); self.w.off(); self.w.card = None; return ONE
        g.insert = insert; g.there = lambda one: True; g.root = lambda one: one.root; g.system = types.SimpleNamespace(unmount=lambda one: True, drives=lambda: []); g.out = lambda one, key='card.out', **kw: self.wait(key, **kw)
        def write(root, cards, files, room=0):
            self.w.hand, self.w.result = files.get('name', 'clean'), ''
            if self.w.hand == 'rescue' or self.w.single: self.w.kept = self.w.hand == 'rescue'
            if self.w.hand == 'install' and not (self.L.all(auto.FIRST) and self.w.flash in ('STOCK', 'HALF') and not a.note('barred')): self.fault('the install card without its proofs')
        auto.card = types.SimpleNamespace(Gone=card.Gone, Foreign=card.Foreign, Full=card.Full, listing=lambda root: {}, write=write, check=lambda *_: None)
        def back(name, look):
            a.left = ONE; a.note('camera', CAMERA)
            if name == 'check': return True, result(self.w.result) if self.w.result else None
            return (True, [self.w.flash.encode() + b'%d' % self.w.copies] * 2) if name == 'backup' else ('new', SHOT)
        a.mine_back = back
        def kept(both, paths):
            folder = os.path.join(self.mine, f'backup-{both[0].decode()}-{len(paths)}'); os.makedirs(folder, exist_ok=True)
            for k in 1, 2:
                path = os.path.join(folder, f'FLASH{k}.BIN'); paths.append(path)
                if not os.path.exists(path):
                    with open(path, 'wb') as f: f.write(both[0])
        a.kept = kept; proof.blank = lambda one: 64
        proof.verdict = lambda pairs, stock: 'CHANGED' if not pairs[0][0].startswith(b'STOCK') else 'SECOND' if pairs[0][0][-1:] == b'2' and len(pairs) < 2 else 'GOOD'
        auto.TRIES, auto.STARTS = 2, 2                                   # of three and five: the third time is like the second
        auto.time = types.SimpleNamespace(strftime=lambda form: 'RESULT-' + self.w.result.strip('?') + '.txt')
    # --- states
    def fields(self): a = self.a; return a.left is not None, a.fresh, a.retry, a.accepted, getattr(a, 'told', None)
    def save(self, to): return to, json.dumps([self.L.proofs, self.L.notes, dict(self.g.state)]), self.fields(), self.w.copy()
    def load(self, state):
        to, notes, (left, a_fresh, a_retry, a_accepted, told), w = state; a = self.a; self.L.proofs, self.L.notes, facts = json.loads(notes); self.g.state.clear(); self.g.state.update(facts)
        a.left, a.fresh, a.retry, a.accepted, a.told = ONE if left else None, a_fresh, a_retry, a_accepted, told; a.had, a.bad, a.cards.saved = set(), set(), set(); self.w = w.copy(); self.hold, self.dark = bool(a.writing()), a.touched(); return to
    def known(self): return tuple(sorted((k, repr(v)) for k, v in self.L.notes.items() if v))
    def place(self):
        """Where in the program we are, with what it has in its variables."""
        out, f = [], sys._getframe(2)
        while f:
            c = f.f_code
            if os.path.basename(c.co_filename) in ('auto.py', 'guide.py'): out.append((c.co_name, f.f_lineno, tuple((k, repr(v)) for k, v in f.f_locals.items() if k not in STALE and isinstance(v, (str, int, bytes, tuple, list, type(None))))))
            f = f.f_back
        return tuple(out)
    @property
    def least(self): return 0
    @least.setter
    def least(self, value):
        f = sys._getframe(1)
        if f.f_code.co_name != 'run' or f.f_code.co_filename != guide.__file__: return
        if self.skip: self.skip = False; return
        if f.f_locals['to'] == 'menu' and not self.a.writing(): self.w.rest(); self.a.retry = self.a.accepted = False
        self.base, self.path = self.save(f.f_locals['to']), []           # a new turn of guide.run: all that counts from here is in this state
    # --- the ui
    def wait(self, key, **kw): self.screen(key, kw)
    def progress(self, part): pass
    def sleep(self, seconds): self.w.tick() if seconds >= 20 else None
    def screen(self, key, kw, answers=()):
        """What must hold on each screen."""
        if self.closed: raise Closed
        if self.todo: return
        self.keys.add(key); w = self.w; self.trail.append(key); text = self.text = said(key, repr(kw), kw, answers)
        if w.writing() and (says_off(text) or key == 'card.in'): self.fault('told to switch off while it writes')
        if not w.wrong and key in CLAIMS and not CLAIMS[key](w): self.fault('not true')
        if not w.wrong and not w.kept and ('rescue card lies ready' in text or 'Keep the rescue card' in text and w.single): self.fault('there is no rescue card')
        if key == 'auto.dark.rescue.one' and ('have' in answers) > w.kept: self.fault('another card taken for the rescue card')
        if key == 'auto.what' and not w.chose and w.flash == 'STOCK': self.fault('led to the offer to install')
    def ask(self, key, answers, **kw):
        if self.closed: raise Closed
        if self.todo:                               # played again, up to where the walk goes on
            option = self.todo.popleft(); self.path.append(option); name, w = option; self.w = w.copy()
            if name.startswith('go '): raise guide.Go(name[3:])
            if name == 'close': self.closed = True; raise Closed
            return name
        self.screen(key, kw, answers); self.w.forget(key, bool(self.a.note('dark'))); self.w.chose |= bool(self.a.note('agreed')); names = [a[0] if isinstance(a, tuple) else a for a in answers]
        node = key, self.w.key(), self.place(), self.known(), ''.join(sorted(self.L.proofs)), self.fields(), tuple(names); node = hash(node)
        if self.came is not None: self.edges[self.came].add(node)
        if self.same: self.out[self.same] = node
        if node not in self.nodes:
            options, lost = self.options(key, names, self.text); self.nodes[node] = key, 'ok' if self.w.flash == 'SDOFF' and self.w.health != 'dead' else self.w.health, self.came, self.by
            if lost: self.fault('no answer is true')
            for name, w in options:
                same = None
                if name in ('close', 'go menu', 'go dark'):              # these lead out of the place where we are: what comes then is the same from many places
                    v = w.copy(); v.rest() if name != 'go dark' and not self.a.writing() else None; same = name, v.key(), self.known(), ''.join(sorted(self.L.proofs)), self.a.fresh if name != 'close' else 0
                    self.edges[node].add(same)
                    if same in self.out: continue
                    self.out[same] = None
                self.open.append((self.base, self.path + [(name, w)], node, same))
        raise Stop
    def options(self, key, names, text):
        """[(answer, the world after it)], and whether there is a state of the camera in which no answer is true."""
        out, lost, w, B = [], False, self.w, self.budget; B = w.wrong + w.mishap if self.late and w.flash == 'STOCK' and not {w.card, w.hand, w.run} & set(WRITERS) else B
        def add(name, v): out.append((name, v))
        hang, charge, worlds = key.startswith('auto.hang'), says_charge(text), []
        if not charge or 'best' in text: worlds += acts(key, w)
        if charge and w.writing(): worlds += acts(key, w)
        elif charge: v = w.copy(); v.flat = False; worlds += acts(key, v)
        if hang and w.phase == 'hang': v = w.copy(); v.goes_flat(); worlds.append(v)          # some time the battery is empty
        if hang and w.phase == 'writing': v = w.copy(); v.tick(); worlds.append(v)
        if not hang and not charge and not w.flat and not w.mishap and w.wrong < B: v = w.copy(); v.goes_flat(); v.mishap = 1; worlds += acts(key, v)[:1]
        for v in worlds:
            if v.wrong + v.mishap > B: continue
            right = truth(key, names, v) & set(names); lost |= not right and not (hang and v.writing())
            for name in names:
                x = (w if name == 'back' else v).copy(); wrong = name not in right
                if wrong and (len(names) < 2 or key in ('menu', 'trouble', 'dark.good', 'auto.menu') or x.wrong or x.wrong + x.mishap + 1 > B): continue
                if wrong: x.wrong = 1
                x.saw = x.light() if key in ('auto.light.install', 'auto.light.remove', 'auto.light.any') else x.saw if hang or key.startswith('auto.read') else ''
                if key == 'menu' and name == 'auto': x.chose = True
                if key == 'auto.dark.rescue' and name == 'have': x.hand = 'rescue'
                if key == 'auto.dark.rescue.one' and name == 'have': x.hand = 'rescue'
                if key == 'auto.rescue' and name == 'one': x.single = True
                add(name, x)
        if not self.hold and key not in ('menu', 'bye'): add('go menu', w.copy())
        if key != 'bye' and self.dark and (w.run in (None, 'frozen') or w.writing()): add('go dark', w.copy())
        if key != 'bye': add('close', w.copy())
        seen, once = set(), []
        for name, x in out:
            if (name, x.key()) not in seen: seen.add((name, x.key())); once.append((name, x))
        return once, lost
    def fault(self, what):
        if self.w.wrong and what == 'told to switch off while it writes' and not self.w.colour: return           # both the colour and the letters were asked about, and both answers were not as it is
        self.found.setdefault((what, self.trail[-1]), self.way(self.came) + [self.by] + self.trail[-3:])
    def way(self, node):
        """The questions that led there, with the answers."""
        out = []
        while node: key, _, node, by = self.nodes[node]; out.append(key); out.append(by)
        return out[::-1]
    # --- the search
    def run(self):
        self.trail, self.closed, self.came, self.by, self.path = [], False, None, '', []; self.w = self.first.copy(); self.L.proofs, self.L.notes = {}, dict(self.notes); self.g.state.update(started=True, ready=True, made='everyday', works='x', camera=True)
        gc.disable(); self.open = collections.deque([(self.save('menu'), [], None, None)]); self.runs, self.out = 0, {}
        while self.open:
            self.base, todo, self.came, self.same = self.open.popleft(); self.todo, self.path, self.trail, self.closed, self.by = collections.deque(todo), [], [], False, todo[-1][0] if todo else ''
            self.play(); self.runs += 1
        self.ends(); return self.name, self.found, len(self.nodes), self.runs, self.keys
    def play(self):
        g, to = self.g, self.load(self.base)
        while True:
            self.skip = True; real = g.menu, self.a.way
            def first(*_): g.menu, self.a.way = real; return to
            g.menu = self.a.way = first
            try: g.run(); return
            except Stop: return
            except Closed:                      # and started again: only what is noted is left
                g.menu, self.a.way = real; a = self.a; a.left = a.fresh = a.told = None; a.retry = a.accepted = self.closed = False; self.hold = bool(a.writing())
                if not self.hold: self.w.rest()
                self.base, self.path = self.save('menu'), []; to = self.load(self.base)
            finally: g.menu, self.a.way = real
    def ends(self):
        """From every screen that can be come to, there is a way of true answers to a right end."""
        back = collections.defaultdict(set)
        for a, to in self.edges.items():
            for b in to: back[self.out[b] if isinstance(b, tuple) else b].add(a)
        for health in {h for _, h, _, _ in self.nodes.values()}:
            good = [n for n, (key, h, _, _) in self.nodes.items() if key in (ENDS[health] if not self.first.always else {'auto.bar.dark', 'auto.half.dark', 'auto.only.fn1', 'auto.only.rescue'})]; seen = set(good)
            while good:
                for a in back[good.pop()]:
                    if a not in seen: seen.add(a); good.append(a)
            for n, (key, h, _, _) in self.nodes.items():
                if h == health and n not in seen and key != 'bye' and (n == next(iter(self.nodes)) or back[n] & seen): self.found.setdefault(('no way to a right end', key), self.way(n))

FAULTS = 'fn1', 'rescue', 'dead', 'silent'
WAYS = {'nothing written': {}, 'menu in another language': dict(foreign=True, late=True), 'colours alike': dict(colour=False, late=True), 'two copies': dict(copies=2, late=True), 'two readings fail': dict(read=2), 'ordinary card, frozen': dict(run='frozen', phase='green', card='ordinary'), 'ordinary card, frozen, orange': dict(run='frozen', phase='orange', card='ordinary'), 'never written, dead': dict(health='dead'), 'battery flat': dict(flat=True), 'never written, starts only with the rescue card': dict(health='rescue', always=True), 'half elsewhere, starts only with the rescue card': dict(flash='HALF', health='rescue', always=True),
        'written elsewhere': dict(flash='SD-ON', removes=True), 'half elsewhere': dict(flash='HALF', removes=True), 'removed elsewhere': dict(flash='SDOFF'), 'writes, from elsewhere': dict(run='install', card='install', phase='writing', then='green'), 'hangs, from elsewhere': dict(run='install', card='install', phase='hang')}
WAYS.update({f'installed here, then {h}': dict(health=h, late=True) for h in FAULTS if h != 'dead'}); WAYS.update({f'written elsewhere, {h}': dict(flash='SD-ON', health=h, removes=True) for h in FAULTS})
WAYS.update({'one card': dict(single=True), 'one card, two copies': dict(single=True, copies=2, late=True), 'one card, two readings fail': dict(single=True, read=2, late=True), 'one card, the rescue card from elsewhere': dict(single=True, kept=True, late=True), 'one card, written elsewhere': dict(single=True, flash='SD-ON', removes=True), 'one card, written elsewhere, rescue': dict(single=True, flash='SD-ON', health='rescue', removes=True), 'one card, half elsewhere': dict(single=True, flash='HALF', removes=True)})
WAYS.update({f'one card, installed here, then {h}': dict(single=True, health=h, late=True) for h in FAULTS if h != 'dead'})
TWO = 'the install card is in the camera'            # here a mishap and a wrong answer in one way
WAYS[TWO] = dict(card='install', chose=True, notes=dict(agreed=True, ever=True, made=True, install='begun', before='STOCK', writing={'card': 'install'}))
WAYS['one card: ' + TWO] = dict(WAYS[TWO], single=True, notes=dict(WAYS[TWO]['notes'], cards='one', there=False, started=True))
def search(name, budget=0):
    case = AutoCase('go'); case.setUp()
    try: return Walk(name, case.folder, budget or 1 + (name == TWO), **WAYS[name]).run()
    finally: case.doCleanups()

class Paths(unittest.TestCase):
    def test_every_way(self):
        with multiprocessing.get_context('fork').Pool(min(8, os.cpu_count() or 1)) as pool: all_ = pool.map(search, sorted(WAYS, key=lambda n: -len(n)), chunksize=1)
        keys, bad = set(), []
        for name, found, nodes, runs, seen in all_:
            keys |= seen
            if '-v' in sys.argv: print(f'{nodes:7} {runs:7}  {name}')
            bad += [f'{name}: {what}: {key}\n      ' + ' > '.join(map(str, way[-24:])) for (what, key), way in found.items()]
        if '-v' in sys.argv: print(sum(a[2] for a in all_), 'places,', sum(a[3] for a in all_), 'steps; screens never come to:', ' '.join(sorted(k for k in screens.SCREENS if k.startswith('auto.') and k not in keys)))
        self.assertEqual(bad, [], '\n' + '\n'.join(bad))

if __name__ == '__main__': unittest.main()
