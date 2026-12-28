"""The automatic start (docs/sd-start.md), the one way here that ends in a write to the camera: copy, rescue card, check card, install card, check card, ordinary starts, everyday card; and off with it again.
Each step opens only by the proof of the one before, and the proofs are looked at again before the install card is made. The camera itself, by the check card, says what is in it, never what this helper believes it has done.
From the moment a card that writes may be in the camera until its light has given an answer (`writing`), the only screens are those about that light, also after a new start of the helper."""
import os, shutil, time
from . import card, proof, recipe
from .autoscreens import CARDS, CHECK, CONFIRM, COPY, EVERYDAY, RESCUE, SHOWS, WRITE
from .ledger import FIRST, LATER, Ledger, digest
from .photo import photo
from .recipe import Bad, sha

TRIES, STARTS = 3, 5
ORANGE, QUIET = 30, 60          # seconds: how long orange may stay (docs/sd-start.md), and how long the light is watched before `no light` counts
LIGHT = {'STOCK': 'blink1', 'SD-ON': 'blink2', 'SDOFF': 'blink3', 'HALF': 'blink4', 'OTHER': 'red_fast', 'READ?': 'red_fast'}         # what the check card shows with each answer
FINAL = ('rom', 'unknown', 'removed', 'twice')

class Halt(Exception):
    """The way ends here for now: a screen that says why."""
    def __init__(self, key, **kw): super().__init__(key); self.key, self.kw = key, kw

class Auto:
    FIRST, LATER = FIRST, LATER
    def __init__(self, guide, folder):
        self.g, self.ui, self.cards = guide, guide.ui, recipe.Cards(folder, guide.builds)
        self.mine = os.path.join(guide.folder, 'mine'); self.ledger = Ledger(self.mine); self.note = self.ledger.note
        self.cards.saved = set(self.note('saved') or ()); self.left, self.fresh, self.had = None, None, set()
        if self.ledger.spoiled: self.note('writing', {'card': 'install'})          # nobody knows any more what is in the camera: the light is asked about first, then everything anew
        self.ui.hold, self.ui.dark = bool(self.writing()), self.touched()

    # --- where we are
    def writing(self): return self.note('writing')
    def write(self, value): self.note('writing', value); self.ui.hold = bool(value)
    def installed(self): return self.ledger.all(LATER, 'after')
    def track(self, step): self.ui.track, self.ui.least, self.ui.dark = True, step, True
    def touched(self): return bool(self.installed() or any(self.note(n) for n in ('install', 'removing', 'writing')))
    def ways(self): return {'auto': self.run, 'auto.go': self.go, 'auto.check': self.look, 'auto.remove': self.remove, 'auto.rescue': self.again_rescue, 'auto.daily': self.daily, 'light': self.light_again, 'dark': self.dark}

    def way(self, name):
        """One of the ways; gives the next. What stops it is said here."""
        self.track(WRITE if self.writing() else CONFIRM if self.installed() else COPY)
        try: return self.ways()[name]()
        except Halt as h: self.left = None; self.ui.ask(h.key, ['menu'], **h.kw); return 'menu'
        finally: self.ui.track, self.ui.least, self.ui.dark = False, 0, self.touched()

    def run(self):
        if not self.note('agreed'):
            if self.g.pages('auto.what') or self.ui.ask('auto.risk', ['yes', 'no']) != 'yes': return 'menu'
            self.note('agreed', True)
            return 'auto.go' if self.ui.ask('auto.have', ['new', 'already']) == 'new' else 'auto.check'
        rescue = ['rescue'] if 'rescue' in self.ledger.holds(FIRST) or self.installed() else []
        a = self.ui.ask('auto.menu', ['go'] + rescue + ['back'] if self.note('install') or self.note('removing') else (['daily', 'check'] if self.ledger.all(LATER) else ['go'] + [['already'], ['check']][self.installed()]) + rescue + ['remove'] * self.installed() + ['back'])
        return {'back': 'menu', 'already': 'auto.check'}.get(a, 'auto.' + a)

    def go(self):
        """What comes next, from the proofs."""
        if not self.note('agreed'): return 'auto'
        self.source()
        while True:
            if self.note('removing'): return self.removed()
            if self.installed(): return self.later()
            if self.note('barred'): raise Halt('auto.bar.' + self.note('barred'))
            if self.note('install'): self.take(*self.check(CONFIRM)); continue            # an install card was started: first of all, what is in the camera?
            have = self.ledger.holds(FIRST)
            if 'check' in have and list(self.ledger.facts('check')['files']) != [self.fresh]: self.ledger.drop('check'); continue        # from an earlier run
            if len(have) < len(FIRST): {'backup': self.backup, 'rescue': self.rescue, 'check': lambda: self.take(*self.check())}[FIRST[len(have)]]()
            elif not self.install(): return 'menu'

    def later(self):
        while not self.ledger.all(LATER):
            if LATER[len(self.ledger.holds(LATER))] == 'daily': return self.daily()
            if self.normal(): return 'dark'
        return 'menu'

    def source(self):
        """Fujifilm's file, which all the cards are made from."""
        self.g.update(); self.cards.sources = self.g.builds.sources

    # --- cards
    def holds(self, root, name):
        """Whether it is our card with this name."""
        want, path = self.cards.recipes[name]['ffboot.bin'], os.path.join(root, 'ffboot.bin')
        return os.path.isfile(path) and os.path.getsize(path) == want['size'] and sha(card.read(root, 'ffboot.bin')) == want['sha256']

    def who(self, root):
        """The newest picture on the card: from an X-T2 with 4.41, and from the camera that we began with. False if there is none."""
        for name in sorted((n for n in card.listing(root) if n.upper().startswith('DCIM/') and n.upper().endswith('.JPG')), key=str.upper, reverse=True):
            try: data = card.read(root, name); facts = photo(data)
            except Bad: continue
            if not facts['camera']: raise Halt('auto.noserial')
            if (facts['make'], facts['model'], facts['firmware']) != ('FUJIFILM', 'X-T2', '4.41') or facts['camera'] != (self.note('camera') or facts['camera']): raise Halt('auto.camera.other')
            if not self.note('camera'): self.note('camera', facts['camera'])
            return name, data
        return False

    def may_use(self, one, name, dark):
        """Whether our files may go on this card; otherwise says what to do, and the card is out."""
        ours, _, foreign = card.sort(one.root, self.cards); rescue = self.holds(one.root, 'rescue')
        if rescue and name != 'rescue': self.ui.ask('auto.isrescue', ['next'])
        elif dark and foreign: self.ui.ask('auto.dark.card', ['next'])
        elif name == 'rescue' and ours and not rescue and not dark: self.ui.ask('auto.same', ['next'])
        elif dark: return True
        elif foreign: self.g.format(one, 'foreign'); return False
        elif self.who(one.root): return True
        else: self.g.out(one); self.ui.ask('photo.none', ['next']); return False
        self.g.out(one); return False

    def put(self, name, room=0, dark=False):
        """This card, read back after an unmount; it is out of the computer when this returns. A card that is still in the reader from the step before is used again. dark: the camera can't format or take a picture."""
        g, writes = self.g, name in ('install', 'remove'); files = self.cards.files(name) if name != 'clean' else {}
        one, self.left, gone, loose = self.left, None, 0, False
        if one and not (g.there(one) and g.root(one)): one = None
        g.no_camera = dark
        try:
            while True:
                if not one: one = g.insert()
                try:
                    if not self.may_use(one, name, dark): one = None; continue
                    self.ui.wait('card.writing')
                    if writes: self.write({'card': name})                                   # from here on it may be in the camera, whatever happens to this program
                    loose = True; card.write(one.root, self.cards, files, room)
                    if not (self.g.system.unmount(one) and g.root(one)) and not g.again(one): one = None; continue
                    card.check(one.root, self.cards, files)
                except card.Foreign: continue
                except card.Full: self.ui.ask('card.full', ['next']); g.root(one); continue
                except card.Gone as e:
                    gone += 1
                    if gone % 2 and g.root(one): continue
                    self.ui.ask('card.gone', ['next'], what=e); one = None; continue
                break
        except BaseException as e:
            if loose and not isinstance(e, (Halt, KeyboardInterrupt)): self.ui.ask('card.unread', ['next'])
            raise
        finally: g.no_camera = False
        if name == 'install': self.note('install', 'begun')
        if name == 'remove': self.note('removing', True)
        try: self.had = {n for n in card.listing(one.root) if n.startswith('DCIM/')}
        except card.Gone: self.had = set()
        g.out(one, 'auto.out', card=CARDS[name])

    def back(self, look):
        """The card comes back from the camera, and `look(root)` reads it. The card stays in the reader for the next step."""
        gone = 0
        while True:
            one = self.g.insert()
            while True:
                try: found = look(one.root); self.left = one; return found
                except card.Gone as e:
                    gone += 1
                    if gone % 2 and self.g.root(one): continue
                    self.ui.ask('card.gone', ['next'], what=e); break

    def mine_back(self, name, look):
        """As back, but only from the card that we made: what another one says is not from now."""
        def read(root):
            try: there = all(card.read(root, n) == data for n, data in self.cards.files(name).items())
            except card.Gone:
                if not os.path.isdir(root): raise
                there = False
            return (look(root),) if there else None
        while True:
            found = self.back(read)
            if found: return found[0]
            one, self.left = self.left, None; self.ui.ask('auto.wrongcard', ['next']); self.g.out(one)

    # --- the light
    def start(self, again=False): self.g.pages(*([] if again else ['slot']), 'auto.keys')
    def asks(self, name, *more): return self.ui.ask('auto.light.' + name, list(SHOWS[name]) + list(more))

    def light(self, name):
        """What the light says, for a card that writes nothing to the camera."""
        pressed = tries = 0; self.start()
        while True:
            a = self.asks(name)
            if a == 'orange_blink': self.ui.wait('auto.working'); self.ui.sleep(20); continue
            if a != 'none': return a
            if not pressed: pressed = 1; self.ui.ask('auto.press', ['next']); continue
            pressed = 0; tries += 1
            if tries == TRIES: raise Halt('auto.never')
            self.ui.ask('auto.again', ['next']); self.start(True)

    def light_again(self): return self.follow(self.writing()['card'], True)

    def follow(self, name, again=False):
        """From the start of a card that writes until its light has an answer that says that it is over. Nothing here leads to the switch, the battery or the card before that. again: the helper, or the user, was away meanwhile."""
        self.track(WRITE); orange = quiet = tries = 0
        if not again: self.start()
        while True:
            a = self.asks(name, *['notyet'] * again)
            if a == 'orange':
                if orange and self.ui.ask('auto.hang', ['light', 'off']) == 'off': return self.over()
                orange = 1; self.ui.wait('auto.wait'); self.ui.sleep(ORANGE); continue
            orange = 0
            if a in ('green', 'green_gap'): self.ui.ask('auto.install.done', ['next']); return self.over()
            if a == 'red': self.ui.ask('auto.refused', ['next']); return self.over()
            if a == 'red_blink': self.ui.ask('auto.failed', ['next']); return self.over()
            if a == 'green_red': self.nothing(); self.ui.ask('auto.low', ['next']); return 'auto.go'
            if a == 'notyet': self.nothing(); return 'auto.go'
            if not quiet: quiet = 1; self.ui.wait('auto.quiet'); self.ui.sleep(QUIET); continue
            quiet = 0
            if self.ui.ask('auto.sure', ['no', 'yes']) == 'no': continue
            tries += 1
            if tries == TRIES: self.nothing(); raise Halt('auto.never')
            self.ui.ask('auto.again', ['next']); self.start(True)

    def over(self):
        """It writes no more. What it did, the check card says."""
        self.write(None); return 'auto.go'

    def nothing(self):
        """The card has not run, or has said that it wrote nothing: no failure of it. But the next card waits for a new answer of the check card."""
        self.note('install', None); self.note('removing', None); self.ledger.drop('check'); self.write(None)

    # --- 1: the copy of the flash
    def backup(self):
        self.track(COPY); self.ui.ask('auto.backup', ['next'])
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.backup.bad', ['next'])
            self.put('backup', room=2 * proof.SIZE)
            if self.light('backup') != 'green_slow': continue
            self.ui.ask('auto.off', ['next'])
            def look(root):
                names = {n.upper(): (n, s) for n, s in card.listing(root).items()}; same = self.who(root)
                return same and all(names.get(f'FLASH{k}.BIN', ('', 0))[1] == proof.SIZE for k in (1, 2)) and [card.read(root, names[f'FLASH{k}.BIN'][0]) for k in (1, 2)]
            both = self.mine_back('backup', look)
            if not both: continue
            self.ui.wait('auto.saving'); word, kb = proof.verdict(*both, self.cards.sources['flash'])
            if word == 'NOT GOOD': continue
            folder = os.path.join(self.mine, time.strftime('backup-%Y%m%d-%H%M%S')); paths = [os.path.join(folder, f'FLASH{k}.BIN') for k in (1, 2)]
            try:
                os.makedirs(folder, mode=0o700, exist_ok=True)
                for path, data in zip(paths, both):
                    with open(path, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
                    if os.name != 'nt': os.chmod(path, 0o600)
                    if digest(path) != sha(data): raise OSError('it was not read back as it was written')
            except OSError as e: raise Halt('auto.disk', what=e)
            self.note('saved', sorted(set(self.note('saved') or ()) | {sha(d) for d in both})); self.cards.saved = set(self.note('saved'))
            if word == 'CHANGED': raise Halt('auto.backup.changed')
            if word == 'ASK': raise Halt('auto.backup.ask', kb=kb, folder=folder)
            self.g.pages('auto.backup.good', 'auto.backup.two', folder=folder, kb=kb)
            self.ledger.prove('backup', paths, camera=self.note('camera')); return
        raise Halt('auto.backup.never')

    # --- 2: the rescue card
    def rescue(self):
        self.track(RESCUE); self.ui.ask('auto.rescue', ['next'])
        if self.left: self.g.out(self.left); self.left = None
        self.g.pages('format', 'picture'); self.put('rescue')
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.again', ['next'])
            self.start(bool(tries))
            if self.ui.ask('auto.rescue.look', ['yes', 'no']) == 'yes': break
        else: raise Halt('auto.rescue.never')
        self.ui.ask('auto.rescue.photo', ['next']); had = self.had
        while True:
            def look(root): new = self.who(root); return new if new and new[0] not in had else None
            new = self.mine_back('rescue', look)
            if new: break
            self.g.out(self.left); self.left = None; self.ui.ask('photo.none', ['next'])
        path = os.path.join(self.mine, 'rescue.jpg')
        try:
            with open(path, 'wb') as f: f.write(new[1])
        except OSError as e: raise Halt('auto.disk', what=e)
        self.ledger.prove('rescue', [path], camera=self.note('camera'))
        self.g.out(self.left); self.left = None; self.ui.ask('auto.rescue.keep', ['next'])

    def again_rescue(self): self.source(); self.ui.ask('auto.rescue', ['next']); self.g.pages('format', 'picture'); self.put('rescue'); return 'auto'

    # --- 3 and 5: what is in the camera
    def check(self, step=CHECK):
        """Runs the check card. (what is in flash, our copy of RESULT.TXT): only when light and file agree, with the known ROM and an accepted card."""
        self.track(step); self.ledger.drop('check'); self.ui.ask('auto.check', ['next'])
        for tries in range(TRIES):
            self.put('check')                                   # an old RESULT.TXT is gone after this
            light = self.light('check'); self.ui.ask('auto.off', ['next'])
            def look(root):
                name = next((n for n in card.listing(root) if n.upper() == 'RESULT.TXT'), None); return name and card.read(root, name, 4097)
            data = self.mine_back('check', look)
            try: said = proof.report(data or b'')
            except Bad:
                if light == 'red_slow': self.bar('rom')
                self.ui.ask('auto.noresult', ['next']); continue
            path = os.path.join(self.mine, time.strftime('RESULT-%Y%m%d-%H%M%S.txt'))
            try:
                with open(path, 'wb') as f: f.write(data)
            except OSError as e: raise Halt('auto.disk', what=e)
            if not said['rom']: self.bar('rom')
            if said['flash'] in ('OTHER', 'READ?'): self.bar('unknown')
            if light != LIGHT[said['flash']]: raise Halt('auto.disagree')
            if not said['accepted']: raise Halt('auto.notaccepted')
            return said['flash'], path
        raise Halt('auto.disagree')

    def bar(self, why):
        """Shuts the installation for good, for this camera."""
        if self.note('barred') != 'rom': self.note('barred', why)
        raise Halt('auto.bar.' + why)

    def take(self, flash, path):
        """The camera's answer decides what is open: `after` for one that is installed, `check` for one that may be installed."""
        tried = self.note('install'); self.note('install', None); self.ledger.drop('check')
        if flash == 'SD-ON':
            self.note('removing', None)
            if self.note('barred') in ('removed', 'twice'): self.note('barred', None)
            self.note('fails', 0)
            if not self.installed(): self.ledger.prove('after', [path], tried=bool(tried)); self.ui.ask('auto.installed', ['next'])
            return
        self.ledger.drop('after')
        if flash == 'SDOFF':
            self.note('removing', None); self.note('barred', 'removed'); self.ui.ask('auto.is.removed', ['next']); return
        if self.note('removing') or self.note('barred'): return
        if tried:                                               # nothing written, or half, which the install card finishes: once more, but only once
            self.note('fails', (self.note('fails') or 0) + 1)
            if self.note('fails') > 1: self.bar('twice')
            self.ui.ask('auto.once', ['next'])
        self.ui.ask('auto.half' if flash == 'HALF' else 'auto.stock', ['next'])
        if self.ledger.all(FIRST, 'rescue'): self.ledger.prove('check', [path], flash=flash, camera=self.note('camera')); self.fresh = path

    def look(self): self.source(); self.take(*self.check(CONFIRM if self.installed() else CHECK)); return 'auto.go' if not self.ledger.all(LATER) else 'auto'

    # --- 4: the install card
    def may_install(self):
        """Whether every proof holds, from the files themselves and not only from what was noted about them."""
        self.ledger.seen.clear(); camera = self.note('camera')
        if not camera or not self.ledger.all(FIRST) or any(self.note(n) for n in ('barred', 'install', 'removing', 'writing')): return False
        if any(self.ledger.facts(n).get('camera') != camera for n in FIRST): return False
        try:
            facts = self.ledger.facts('check')
            if list(facts['files']) != [self.fresh]: return False
            with open(self.fresh, 'rb') as f: said = proof.report(f.read())
            if said != {'flash': facts['flash'], 'rom': True, 'accepted': True} or facts['flash'] not in ('STOCK', 'HALF'): return False
            seen, = self.ledger.facts('rescue')['files']
            with open(seen, 'rb') as f:
                if photo(f.read()) != {'make': 'FUJIFILM', 'model': 'X-T2', 'firmware': '4.41', 'camera': camera}: return False
            both = []
            for path in sorted(self.ledger.facts('backup')['files']):
                with open(path, 'rb') as f: both.append(f.read())
            return len(both) == 2 and proof.verdict(*both, self.cards.sources['flash'])[0] == 'GOOD'
        except (OSError, Bad, KeyError, ValueError): return False

    def install(self):
        """False if the user does not want to now. True: look at the proofs again."""
        self.track(WRITE)
        if self.g.pages('auto.write') or self.ui.ask('auto.full', ['yes', 'no']) != 'yes' or self.ui.ask('auto.word.install', ['yes', 'no']) != 'yes': return False
        self.ui.wait('auto.saving')
        if not self.may_install(): self.ledger.drop('check'); return True
        self.put('install'); self.follow('install'); return True

    # --- after it
    def normal(self):
        """Ordinary starts. True if one did not go well. Not asked for where the start was in the camera before this helper saw it."""
        if self.ledger.facts('after')['tried']:
            self.track(CONFIRM)
            if not self.note('five'): self.put('clean')
            for n in range(self.note('five') or 0, STARTS):
                if self.ui.ask('auto.five', ['yes', 'no'], n=n + 1) != 'yes': return True
                self.note('five', n + 1)
            if self.ui.ask('auto.ordinary', ['yes', 'no']) != 'yes': return True
        self.ledger.prove('normal'); self.note('five', None); return False

    def daily(self):
        self.source(); self.track(EVERYDAY); self.put('daily'); self.g.pages('slot')
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.daily.no', ['next'])
            self.ui.ask('auto.on', ['next'])
            if self.ui.ask('auto.daily', ['yes', 'no']) == 'yes': break
        else: raise Halt('auto.daily.never')
        if not self.ledger.all(LATER): self.ledger.prove('daily')
        self.ui.ask('auto.done', ['menu']); return 'menu'

    # --- away with it
    def remove(self):
        self.source(); self.ui.ask('auto.remove', ['next']); flash, path = self.check(CONFIRM); self.take(flash, path)
        if flash == 'SDOFF': return 'auto.go'
        if flash not in ('SD-ON', 'HALF'): raise Halt('auto.remove.nothing')
        self.track(WRITE)
        if self.ui.ask('auto.full', ['yes', 'no']) != 'yes' or self.ui.ask('auto.word.remove', ['yes', 'no']) != 'yes': return 'menu'
        self.put('remove'); return self.follow('remove')

    def removed(self):
        """A removal card was started: the check card says what came of it. A removal that failed never leads to the install card."""
        flash, path = self.check(CONFIRM); self.take(flash, path)
        if flash == 'SDOFF': return 'menu'
        if flash == 'STOCK': self.note('removing', None)
        elif flash == 'HALF': self.note('removing', None); self.note('barred', 'twice')
        raise Halt('auto.remove.failed')

    # --- the camera is dark
    def dark(self):
        """From the easiest to the rescue card, in the order of docs/sd-start.md. Writes nothing to the camera, and never leads to Fujifilm's update."""
        ask = self.ui.ask
        if self.writing():
            self.track(WRITE)
            for once in range(2):
                if ask('auto.dark.light', ['light', 'no']) == 'light': return 'light'
                if not once: self.ui.wait('auto.quiet'); self.ui.sleep(QUIET)
        ask('auto.dark.out', ['next']); self.write(None); self.left = None
        if ask('auto.dark.plain', ['yes', 'no']) == 'yes' or ask('auto.dark.fn1', ['yes', 'no']) == 'yes': return {'menu': 'menu', 'check': 'auto.go' if self.note('install') or self.note('removing') else 'auto.check'}[ask('auto.dark.fine', ['check', 'menu'])]
        while True:
            if ask('auto.dark.rescue', ['have', 'make']) == 'make': self.source(); self.put('rescue', dark=True)
            for tries in range(TRIES):
                if tries: ask('auto.again', ['next'])
                self.start(bool(tries))
                if ask('auto.dark.back', ['yes', 'no']) == 'yes':
                    a = ask('auto.dark.saved', ['check', 'remove', 'menu']); return a if a == 'menu' else 'auto.go' if a == 'check' and (self.note('install') or self.note('removing')) else 'auto.' + a
            if ask('auto.dark.stop', ['again', 'menu']) == 'menu': return 'menu'
