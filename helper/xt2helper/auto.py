"""The automatic start (docs/sd-start.md), the one way here that ends in a write to the camera: copy, rescue card, check card, install card, check card, ordinary starts, everyday card; and off with it again.
Each step opens only by the proof of the one before, and the proofs are looked at again before the install card is made. The camera itself, by the check card, says what is in it, never what this helper believes it has done.
From the moment a card that writes may be in the camera until its light has given an answer (`writing`), the only screens are those about that light, also after a new start of the helper."""
import os, shutil, time
from . import card, proof, recipe
from .autoscreens import CARDS, CHECK, CONFIRM, COPY, EVERYDAY, KEEP, READS, READY, RESCUE, SHOWS, OVER, USED, WRITE
from .ledger import FIRST, LATER, Ledger, digest
from .photo import photo
from .recipe import Bad, sha

TRIES, STARTS = 3, 5
ORANGE, QUIET = 30, 60          # seconds: how long orange may stay (docs/sd-start.md), also before a light that says `done` is believed; and how long the light is watched before `no light` counts
PICTURE = 100 << 20             # room on the card for the picture that is taken with it
LIGHT = {'STOCK': 'blink1', 'SD-ON': 'blink2', 'SDOFF': 'blink3', 'HALF': 'blink4', 'OTHER': 'red_fast', 'READ?': 'red_fast'}         # what the check card shows with each answer

class Halt(Exception):
    """The way ends here for now: a screen that says why."""
    def __init__(self, key, **kw): super().__init__(key); self.key, self.kw = key, kw

class Turn(Exception):
    """Another of the ways, from the middle of this one."""
    def __init__(self, to): super().__init__(to); self.to = to

class Auto:
    FIRST, LATER = FIRST, LATER
    def __init__(self, guide, folder):
        self.g, self.ui, self.cards = guide, guide.ui, recipe.Cards(folder, guide.builds)
        self.mine = os.path.join(guide.folder, 'mine'); self.ledger = Ledger(self.mine); self.note = self.ledger.note
        self.cards.saved = set(self.note('saved') or ()); self.left, self.fresh, self.had, self.bad, self.retry, self.accepted, self.told = None, None, set(), set(), False, False, False
        if self.ledger.spoiled: self.note('ever', True); self.note('made', True); self.note('writing', {'card': 'any'})          # nobody knows any more what is in the camera: the light is asked about first, then everything anew
        self.ui.hold, self.ui.dark = bool(self.writing()), self.touched()

    # --- where we are
    def writing(self): return self.note('writing')
    def write(self, value):
        if value: self.note('ever', True)
        if value and value['card'] != 'any': self.note('made', True)
        self.note('writing', value); self.ui.hold = bool(value)
    def installed(self): return self.ledger.all(LATER, 'after')
    def track(self, step): self.ui.track, self.ui.least, self.ui.dark = True, step, True
    def touched(self):
        """Whether the camera may have been written to, now or at any time: `ever` is never taken away again. False only means that this folder knows of nothing."""
        return bool(self.note('ever'))
    def ways(self): return {'auto': self.run, 'auto.go': self.go, 'auto.check': self.look, 'auto.remove': self.remove, 'auto.rescue': self.again_rescue, 'auto.daily': self.daily, 'light': self.light_again, 'dark': self.dark}

    def way(self, name):
        """One of the ways; gives the next. What stops it is said here."""
        self.track(WRITE if self.writing() else CONFIRM if self.installed() else COPY)
        try: return self.ways()[name]()
        except Turn as t: self.left = None; return t.to
        except Halt as h: self.left = None; self.ui.ask(h.key, ['menu'], **h.kw); return 'menu'
        finally: self.ui.track, self.ui.least, self.ui.dark = False, 0, self.touched()

    def run(self):
        if not self.note('agreed'):
            if self.g.pages('auto.what', 'auto.undo') or self.ui.ask('auto.risk', ['yes', 'no']) != 'yes': return 'menu'
            self.note('agreed', True)
            if self.installed(): return 'auto.go'
            if self.ui.ask('auto.have', ['new', 'already']) == 'new': return 'auto.go'
            self.note('ever', True); return 'auto.check'
        rescue = ['rescue'] if 'rescue' in self.ledger.holds(FIRST) or self.installed() else []
        a = self.ui.ask('auto.menu', ['go'] + rescue + ['back'] if self.note('install') or self.note('removing') else (['daily', 'check'] if self.ledger.all(LATER) and not self.note('dark') else ['go'] + [['already'], ['check']][self.installed()]) + rescue + ['remove'] * bool(self.installed() or self.note('barred') in ('twice', 'removal') or self.note('half')) + ['back'])
        return {'back': 'menu', 'already': 'auto.check'}.get(a, 'auto.' + a)

    def go(self):
        """What comes next, from the proofs."""
        if not self.note('agreed'): return 'auto.check' if self.touched() else 'auto'            # who only had trouble is not led to the offer to install
        self.source()
        while True:
            if self.note('removing'): return self.removed()
            if self.installed(): return self.later()
            if self.note('dark') and not self.told or self.note('barred') == 'unread': self.take(*self.check()); continue          # what is in it, and whether it still is so
            if self.note('barred'): raise Halt('auto.bar.' + self.note('barred'))
            if self.note('install'): self.take(*self.check(CONFIRM)); continue            # an install card may have been started: first of all, what is in the camera?
            have = self.ledger.holds(FIRST)
            if 'check' in have and self.ledger.paths('check') != [self.fresh]: self.ledger.drop('check'); continue        # from an earlier run
            if len(have) < len(FIRST): {'backup': self.backup, 'rescue': self.rescue, 'check': lambda: self.take(*self.check())}[FIRST[len(have)]]()
            elif not self.install(): return 'menu'

    def later(self):
        if not self.awake(): raise self.only()
        while not self.ledger.all(LATER):
            if LATER[len(self.ledger.holds(LATER))] == 'daily': return self.daily()
            if self.normal(): return 'dark'
        return 'menu'

    # --- a camera that did not start by itself
    def awake(self):
        """Whether it starts by itself. What was noted about a bad start goes away when the user says that it does again, and only then."""
        if not self.note('dark'): return True
        if self.ui.ask('auto.still', ['yes', 'no']) != 'yes': return False
        self.woke(); return True
    def woke(self):
        """The ordinary starts have to be seen again."""
        if self.note('dark'): self.note('dark', None); self.note('woke', True); self.note('five', None); self.ledger.drop('normal')
    def only(self): return Halt('auto.only.fn1', keep=KEEP['fn1', self.apart()]) if self.note('dark') == 'fn1' else Halt('auto.only.rescue', use=USED[self.one()])

    def source(self):
        """Fujifilm's file, which all the cards are made from."""
        self.g.update(); self.cards.sources = self.g.builds.sources

    # --- one card or two
    def one(self):
        """Whether the user has only one card. Then the rescue card is written over once it has started, and made again on this computer when it is wanted. The proof of it is the same."""
        return self.note('cards') == 'one'
    def apart(self):
        """Whether there should be a rescue card that was kept, as far as this folder knows."""
        return self.note('cards') == 'two' or not self.note('cards') and 'rescue' in self.ledger.holds(FIRST)
    def choose(self):
        """Asked each time that a rescue card is to be made. True: one card. From one to two only when the other card has started: until then there is no rescue card that was kept."""
        one = self.ui.ask('auto.rescue', ['next', 'one']) == 'one' and self.single()
        if not one and not self.one(): self.note('cards', 'two')
        if self.left and not one: self.g.out(self.left); self.left = None
        return one
    def single(self):
        """The user says that there is only one card. Where a rescue card may have been kept, asked once more: it would no longer be stopped from being written over. Whether it is so."""
        if self.apart() and self.ui.ask('auto.rescue.gone', ['next', 'one']) == 'next': return False
        if not self.one(): self.note('there', False)
        self.note('cards', 'one'); return True
    def spare(self):
        """The rescue card is in the computer, and another card is to be made: whether it may be written over. Who was never asked, is asked now."""
        if self.one(): return True
        if self.note('cards'): return self.ui.ask('auto.isrescue', ['next', 'one']) == 'one' and self.single()
        if self.ui.ask('auto.isrescue.any', ['next', 'one']) == 'next': return False
        self.note('cards', 'one'); return True

    # --- cards
    def holds(self, root, name):
        """Whether it is our card with this name."""
        want, path = self.cards.recipes[name]['ffboot.bin'], os.path.join(root, 'ffboot.bin')
        return os.path.isfile(path) and os.path.getsize(path) == want['size'] and sha(card.read(root, 'ffboot.bin')) == want['sha256']

    def who(self, root, had=()):
        """The newest picture on the card that is not in `had`: from an X-T2 with 4.41, and from the camera that we began with. False if there is none."""
        for name in sorted((n for n in card.listing(root) if n not in had and n.upper().startswith('DCIM/') and n.upper().endswith('.JPG')), key=str.upper, reverse=True):
            try: data = card.read(root, name); facts = photo(data)
            except Bad: continue
            if not facts['camera']: raise Halt('auto.noserial')
            if (facts['make'], facts['model'], facts['firmware']) != ('FUJIFILM', 'X-T2', '4.41') or facts['camera'] != (self.note('camera') or facts['camera']): raise Halt('auto.camera.other')
            if not self.note('camera'): self.note('camera', facts['camera'])
            return name, data
        return False

    def may_use(self, one, name, dark, same=False):
        """Whether our files may go on this card; otherwise says what to do, and the card is out. same: the rescue card may be the card that the others were on. 'one': it is not yet looked at with that, but from now on it may."""
        ours, _, foreign = card.sort(one.root, self.cards); rescue = self.holds(one.root, 'rescue')
        if rescue and name != 'rescue' and not self.spare(): pass
        elif self.only_copy(one.root) and not (name == 'backup' and self.retry): self.ui.ask('auto.iscopy', ['next'])           # the one of a run that failed just now is formatted away
        elif dark and foreign: self.ui.ask('auto.dark.card', ['next'])
        elif name == 'rescue' and ours and not rescue and not dark and not same and not any(n.upper() == 'RESCUE.TXT' for n in ours):
            if self.ui.ask('auto.same', ['next', 'one']) == 'one' and self.single(): return 'one'
        elif dark: return True
        elif foreign: self.g.format(one, 'foreign'); return False
        elif self.who(one.root): return True
        else: self.g.out(one); self.ui.ask('photo.none', ['next']); return False
        self.g.out(one); return False

    def only_copy(self, root):
        """Whether there is a whole copy of a flash on it that is not on the computer, and that we don't know to be a bad one."""
        for name, size in card.listing(root).items():
            if name.upper() in ('FLASH1.BIN', 'FLASH2.BIN') and size == proof.SIZE and sha(card.read(root, name)) not in self.cards.saved | self.bad: return True
        return False

    def keeps(self, one):
        """For the ordinary way, which would have such a card formatted or written over: None if it is no card of ours that is to be kept; else what to do instead, and the card is out."""
        names = {n.upper() for n in card.listing(one.root)}
        if (self.holds(one.root, 'rescue') or 'RESCUE.TXT' in names) and not self.spare(): pass
        elif self.only_copy(one.root): self.ui.ask('auto.iscopy', ['next'])
        elif 'FFAUTO.BIN' in names and 'CHECK.TXT' not in names:
            if self.ui.ask('auto.isdaily', ['daily', 'other']) == 'daily': self.left = one; return 'auto.daily'
        else:
            if self.one(): self.note('there', False)            # it is made into something else
            return None
        self.g.out(one); return 'other'

    def put(self, name, room=0, dark=False, same=False):
        """This card, read back after an unmount; it is out of the computer when this returns. A card that is still in the reader from the step before is used again. dark: the camera can't format or take a picture. same: as in may_use; gives it back, as the user may have said on the way that there is only one card."""
        g, writes = self.g, name in ('install', 'remove'); files = self.cards.files(name) if name != 'clean' else {}
        one, self.left, gone, loose = self.left, None, 0, False
        if one and not (g.there(one) and g.root(one)): one = None
        g.no_camera = dark
        try:
            while True:
                if not one: one = g.insert()
                try:
                    fit = self.may_use(one, name, dark, same)
                    if fit == 'one': same = True; continue
                    if not fit: one = None; continue
                    self.had = {n for n in card.listing(one.root) if n.startswith('DCIM/')}
                    self.ui.wait('card.writing')
                    if writes: self.write({'card': name})                                   # from here on it may be in the camera, whatever happens to this program
                    if self.one(): self.note('there', False)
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
        if name == 'rescue' and self.one(): self.note('there', True)              # until the next card is made
        if name == 'install': self.note('install', 'begun'); self.note('before', self.ledger.facts('check').get('flash'))
        if name == 'remove': self.note('removing', True)
        g.out(one, 'auto.out', card=CARDS[name]); return same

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
    def starts(self):
        """The light said nothing, or the camera went off. Where it may have been written to, nobody can say that it can be used as before: the user is asked."""
        if not self.touched(): raise Halt('auto.never')
        if self.ui.ask('auto.starts', ['yes', 'no']) == 'no': raise Turn('dark')

    def light(self, name):
        """What the light says, for a card that writes nothing to the camera."""
        pressed = tries = 0; self.start()
        while True:
            a = self.asks(name)
            if a == 'orange_blink': self.ui.wait('auto.working'); self.ui.sleep(20); continue
            if a != 'none': return a
            if not pressed: pressed = 1; self.ui.ask('auto.press', ['next']); continue
            pressed = 0; tries += 1
            if tries == TRIES: self.starts(); raise Halt('auto.never.wrote')
            self.ui.ask('auto.again', ['next']); self.start(True)

    def light_again(self): return self.follow(self.writing()['card'], True)

    def follow(self, name, again=False):
        """From the start of a card that writes until it is over. Nothing here leads to the switch, the battery or the card before that. The colour alone never says it: orange and green are alike to many. After every light but orange it waits, and then the letters that the program has put into the menu decide. again: the helper, or the user, was away meanwhile."""
        self.track(WRITE); orange = quiet = tries = 0
        if not again: self.start()
        while True:
            a = self.asks(name, *['notyet'] * again)
            if a == 'orange' and not orange:                # for long: the menu is asked then, as with any other light
                orange = 1; self.ui.wait('auto.wait'); self.ui.sleep(ORANGE); continue
            if a == 'notyet':
                if self.notyet(): return self.other()
                continue
            if a != 'none':
                if a != 'orange': self.ui.wait('auto.second'); self.ui.sleep(ORANGE)
                said = self.letters(name)
                if a == 'orange' and said in READS[:4]:           # the two do not go together, but orange and green are alike to many: the letters once more
                    self.ui.wait('auto.wait'); self.ui.sleep(ORANGE)
                    if self.letters(name) != said: continue
                if said == 'battery': self.ui.ask('auto.low', ['next']); return self.nothing()
                if said in READS[:3]: self.ui.ask({'good': 'auto.install.done', 'refused': 'auto.refused', 'error': 'auto.failed'}[said], ['next']); return self.over()
                if said == 'plain': self.ui.ask('auto.idle', ['next']); return self.nothing()
                if orange and self.hangs(name): return self.other()                 # the menu does not open, so that nothing says that it is over: as with orange
                orange = 1; self.ui.wait('auto.wait'); self.ui.sleep(ORANGE); continue
            orange = 0
            if not quiet: quiet = 1; self.ui.wait('auto.quiet'); self.ui.sleep(QUIET); continue
            quiet = 0
            if self.ui.ask('auto.sure', ['no', 'yes']) == 'no': continue
            if self.ui.ask('auto.screen', ['yes', 'no']) == 'no': raise Turn('dark')
            tries += 1
            if tries == TRIES: self.nothing(); self.starts(); raise Halt('auto.never.wrote')
            self.ui.ask('auto.again', ['next']); self.start(True)

    def letters(self, name):
        """What stands in the menu. The program works in the task that opens the menu, and does not begin while the menu is open (sdstart/program.c, `turn`): a menu that opens is never in the middle of a write. But the program knows only the English menu."""
        said = self.ui.ask('auto.read.' + name, list(READS))
        if said == 'plain': self.ui.ask('auto.english', ['next']); said = self.ui.ask('auto.read.' + name, list(READS))
        return said

    def notyet(self): return self.ui.ask('auto.sure.notyet', ['no', 'yes']) == 'yes'
    def other(self):
        """No card that writes was started. Who came here with a dark camera goes on with that."""
        dark = self.writing().get('dark'); self.nothing(); return 'dark' if dark else 'auto.go'

    def hangs(self, name):
        """It does not come to an end. The camera stays on, for as long as it does. True: it is no card that writes."""
        a = self.ui.ask('auto.hang.any', ['light', 'opens', 'off', 'notyet']) if name == 'any' else self.ui.ask('auto.hang', ['light', 'opens', 'off'])
        if a == 'notyet': return self.notyet()
        if a != 'off' or self.ui.ask('auto.sure', ['no', 'yes']) == 'no': return False
        self.ui.ask('auto.wentoff', ['next']); self.over(); self.starts(); raise Turn('auto.go')

    def over(self):
        """It writes no more. What it did, the check card says."""
        self.write(None); return 'auto.go'

    def nothing(self):
        """The user says that the card has not run, or that it wrote nothing: no failure of it. But a press can be wrong, so that the check card is asked: `maybe`."""
        self.unsure(); self.ledger.drop('check'); self.write(None); return 'auto.go'

    def unsure(self):
        for n in 'install', 'removing':
            if self.note(n): self.note(n, 'maybe')

    # --- 1: the copy of the flash
    def backup(self):
        self.track(COPY); self.ui.ask('auto.backup', ['next']); stock = self.cards.sources['flash']
        pairs, paths = [self.copied()], []
        self.kept(pairs[0], paths); word = proof.verdict(pairs, stock); kb = proof.blank(pairs[0][0]); folder = os.path.dirname(paths[0])
        if word == 'CHANGED': self.note('ever', True); raise Halt('auto.backup.changed')
        if word == 'SECOND':
            self.ui.ask('auto.backup.empty', ['next'], kb=kb); pairs.append(self.copied()); self.kept(pairs[1], paths); word = proof.verdict(pairs, stock)
            if word != 'GOOD': self.bar('copies')
            if self.ui.ask('auto.backup.agree', ['yes', 'no'], kb=kb) != 'yes': raise Halt('auto.backup.ask', kb=kb, folder=folder)
        self.g.pages('auto.backup.good', 'auto.backup.two', folder='\n'.join(dict.fromkeys(map(os.path.dirname, paths))), kb=kb)
        self.ledger.prove('backup', paths, camera=self.note('camera'))

    def copied(self):
        """One run of the copy card: its two files, which are the same and look like the flash of an X-T2 with 4.41."""
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.backup.bad', ['next'])
            self.retry = tries > 0; self.put('backup', room=2 * proof.SIZE + PICTURE)
            if self.light('backup') != 'green_slow': continue
            self.ui.ask('auto.shot', ['next'])
            def look(root):
                names = {n.upper(): (n, s) for n, s in card.listing(root).items()}; same = self.who(root, self.had)
                return bool(same), all(names.get(f'FLASH{k}.BIN', ('', 0))[1] == proof.SIZE for k in (1, 2)) and [card.read(root, names[f'FLASH{k}.BIN'][0]) for k in (1, 2)]
            shot, both = self.mine_back('backup', look)
            if not both: continue
            self.ui.wait('auto.saving'); good = proof.verdict([both], self.cards.sources['flash']) != 'NOT GOOD'
            if good and shot: return both
            self.bad |= {sha(d) for d in both}; self.cards.saved |= self.bad                    # ours to write over
            if good: self.ui.ask('auto.noshot', ['next'])
        raise Halt('auto.backup.never')

    def kept(self, both, paths):
        """Saves them in a folder of their own, and adds their paths."""
        folder = base = os.path.join(self.mine, time.strftime('backup-%Y%m%d-%H%M%S')); n = 1
        while os.path.exists(folder): n += 1; folder = f'{base}-{n}'
        new = [os.path.join(folder, f'FLASH{k}.BIN') for k in (1, 2)]
        try:
            os.makedirs(folder, mode=0o700)
            for path, data in zip(new, both):
                with open(path, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
                if os.name != 'nt': os.chmod(path, 0o600)
                if digest(path) != sha(data): raise OSError('it was not read back as it was written')
        except OSError as e: raise Halt('auto.disk', what=e)
        self.note('saved', sorted(set(self.note('saved') or ()) | {sha(d) for d in both})); self.cards.saved |= set(self.note('saved')); paths += new

    # --- 2: the rescue card
    def rescue(self):
        self.track(RESCUE); one = self.rescue_starts(self.choose()); self.ui.ask('auto.rescue.photo', ['next']); had = self.had
        while True:
            new = self.mine_back('rescue', lambda root: self.who(root, had))
            if new: break
            self.g.out(self.left); self.left = None; self.ui.ask('photo.none', ['next'])
        path = os.path.join(self.mine, 'rescue.jpg')
        try:
            with open(path, 'wb') as f: f.write(new[1])
        except OSError as e: raise Halt('auto.disk', what=e)
        self.ledger.prove('rescue', [path], camera=self.note('camera'))
        if one: self.ui.ask('auto.rescue.over', ['next']); return               # the card stays in the reader, for the check card
        self.g.out(self.left); self.left = None; self.ui.ask('auto.rescue.keep', ['next'])

    def rescue_starts(self, one):
        """Made, and seen to start in the camera. The one card is not formatted for it: it may be the everyday card, with pictures on it. Gives whether it is the one card."""
        if not one: self.g.pages('format', 'picture')
        one = self.put('rescue', same=one)
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.again', ['next'])
            self.start(bool(tries))
            if self.ui.ask('auto.rescue.look', ['yes', 'no']) == 'yes':
                if one: self.note('started', True)
                else: self.note('cards', 'two')
                return one
        raise Halt('auto.rescue.never')

    def again_rescue(self, menu=True):
        """menu: chosen there, and not on the way to another card."""
        self.source(); one = self.rescue_starts(self.choose()); self.ui.ask('auto.off', ['next'])
        self.ui.ask(('auto.rescue.again' if menu and self.installed() else 'auto.rescue.over') if one else 'auto.rescue.keep', ['next']); return 'auto'

    # --- 3 and 5: what is in the camera
    def check(self, step=CHECK):
        """Runs the check card. (what is in flash, our copy of RESULT.TXT): only when light and file agree, with the known ROM, and with a picture of the same camera that was taken while the card was in it. self.accepted: whether the start could read this card."""
        self.track(step); self.ledger.drop('check'); self.ui.ask('auto.check', ['next']); red = unread = 0
        for tries in range(TRIES):
            self.put('check', room=PICTURE)                     # an old RESULT.TXT is gone after this
            light = self.light('check'); self.ui.ask('auto.shot', ['next'])
            def look(root):
                name = next((n for n in card.listing(root) if n.upper() == 'RESULT.TXT'), None); return bool(self.who(root, self.had)), name and card.read(root, name, 4097)
            shot, data = self.mine_back('check', look)
            try: said = proof.report(data or b'')
            except Bad:
                red += light == 'red_slow'
                if red > 1: self.bar('rom')
                self.ui.ask('auto.noresult', ['next']); continue
            if not shot: self.ui.ask('auto.noshot', ['next']); continue
            path = os.path.join(self.mine, time.strftime('RESULT-%Y%m%d-%H%M%S.txt'))
            try:
                with open(path, 'wb') as f: f.write(data)
            except OSError as e: raise Halt('auto.disk', what=e)
            if not said['rom']: self.bar('rom')
            if said['flash'] == 'READ?':                            # it could not read: that says nothing about what is in it
                unread += 1
                if unread > 1: self.bar('unread')
                self.ui.ask('auto.unread', ['next']); continue
            if said['flash'] == 'OTHER': self.note('ever', True); self.bar('unknown')
            if light != LIGHT[said['flash']]: raise Halt('auto.disagree')
            self.accepted = said['accepted']; return said['flash'], path
        raise Halt('auto.disagree')

    def bar(self, why):
        """Shuts the installation for this camera: for good, but for `unread`, which the next good check takes away."""
        if self.note('barred') != 'rom' and (why != 'unread' or not self.note('barred')): self.note('barred', why)
        raise Halt('auto.bar.' + why)

    def take(self, flash, path, remove=False):
        """The camera's answer decides what is open: `after` for one that is installed, `check` for one that may be installed. remove: a removal is under way, which nothing here stops."""
        tried = self.note('install'); self.note('install', None); self.ledger.drop('check')
        if self.note('barred') == 'unread': self.note('barred', None)           # the proofs are looked at again in any case
        if flash != 'STOCK': self.note('ever', True)
        if flash == 'SD-ON':
            self.note('removing', None); self.note('half', None)
            if self.note('barred') in ('removed', 'twice', 'removal'): self.note('barred', None)
            self.note('fails', 0)
            if not self.installed():
                self.ledger.prove('after', [path], tried=bool(self.note('made')))
                if not remove and not self.note('dark'): self.ui.ask('auto.installed' if self.note('made') else 'auto.installed.before', ['next'])
            if not remove and not self.accepted: self.ui.ask('auto.installed.othercard', ['next'])
            return
        self.ledger.drop('after')
        if flash == 'SDOFF':
            self.note('removing', None); self.note('half', None); self.note('barred', 'removed'); self.ui.ask('auto.is.removed', ['next'])
            if not self.awake(): raise self.only()
            return
        if remove:
            if flash == 'HALF': self.ui.ask('auto.half.remove', ['next'])
            return
        if self.note('removing'): return
        if not self.told and not self.awake():                  # it did not start by itself, and that is not explained
            if flash == 'STOCK': raise Halt('auto.bar.dark')
            if self.ui.ask('auto.half.dark', ['menu', 'told']) == 'menu': raise Turn('menu')
            self.told = True
        if self.note('barred'): return
        self.note('half', flash == 'HALF' and 'backup' not in self.ledger.holds(FIRST))            # from another folder: a copy taken now is not one of Fujifilm's start, and without that nothing is installed
        if self.note('half'): raise Halt('auto.half.nocopy')
        if flash == 'STOCK' and not self.note('agreed'): raise Halt('auto.clean')
        if tried and (tried != 'maybe' or flash == 'HALF' != self.note('before')):     # nothing written, or half, which the install card finishes: once more, but only once
            self.note('fails', (self.note('fails') or 0) + 1)
            if self.note('fails') > 1: self.bar('twice')
            self.ui.ask('auto.once', ['next'])
        self.ui.ask('auto.half' if flash == 'HALF' else 'auto.stock', ['next'])
        if not self.accepted: raise Halt('auto.notaccepted')
        if self.ledger.all(FIRST, 'rescue'): self.ledger.prove('check', [path], flash=flash, camera=self.note('camera')); self.fresh = path

    def look(self):
        self.source(); flash, path = self.check(CONFIRM if self.installed() else CHECK); self.take(flash, path)
        if self.installed() and not self.awake(): raise self.only()
        if not self.note('agreed'): return 'menu' if flash == 'SDOFF' else 'auto'
        return 'auto.go' if not self.ledger.all(LATER) else 'auto'

    # --- 4: the install card
    def may_install(self):
        """Whether every proof holds, from the files themselves and not only from what was noted about them."""
        self.ledger.seen.clear(); camera = self.note('camera')
        if not camera or not self.ledger.all(FIRST) or any(self.note(n) for n in ('barred', 'install', 'removing', 'writing')) or self.note('dark') and self.ledger.facts('check').get('flash') != 'HALF': return False
        if any(self.ledger.facts(n).get('camera') != camera for n in FIRST): return False
        try:
            facts = self.ledger.facts('check')
            if self.ledger.paths('check') != [self.fresh]: return False
            with open(self.fresh, 'rb') as f: said = proof.report(f.read())
            if said != {'flash': facts['flash'], 'rom': True, 'accepted': True} or facts['flash'] not in ('STOCK', 'HALF'): return False
            seen, = self.ledger.paths('rescue')
            with open(seen, 'rb') as f:
                if photo(f.read()) != {'make': 'FUJIFILM', 'model': 'X-T2', 'firmware': '4.41', 'camera': camera}: return False
            pairs = {}
            for path in self.ledger.paths('backup'):
                with open(path, 'rb') as f: pairs.setdefault(os.path.dirname(path), []).append(f.read())
            return all(len(p) == 2 for p in pairs.values()) and proof.verdict(list(pairs.values()), self.cards.sources['flash']) == 'GOOD'
        except (OSError, Bad, KeyError, ValueError): return False

    def install(self):
        """False if the user does not want to now. True: look at the proofs again."""
        self.track(WRITE)
        if self.g.pages('auto.write', ready=READY[self.one()]) or self.ui.ask('auto.full', ['yes', 'no']) != 'yes' or self.ui.ask('auto.word.install', ['yes', 'no']) != 'yes': return False
        self.ui.wait('auto.saving')
        if not self.may_install(): self.ledger.drop('check'); return True
        self.put('install'); self.follow('install'); return True

    # --- after it
    def normal(self):
        """Ordinary starts. True if one did not go well. Not asked for where the start was in the camera before this helper saw it."""
        if self.ledger.facts('after')['tried'] or self.note('woke'):
            self.track(CONFIRM)
            if not self.note('five'): self.put('clean')
            for n in range(self.note('five') or 0, STARTS):
                if self.ui.ask('auto.five', ['yes', 'no'], n=n + 1) != 'yes': return True
                self.note('five', n + 1)
            if self.ui.ask('auto.ordinary', ['yes', 'no']) != 'yes': return True
        self.ledger.prove('normal'); self.note('five', None); self.note('woke', None); return False

    def daily(self):
        self.source(); self.track(EVERYDAY); self.put('daily'); self.g.pages('slot')
        for tries in range(TRIES):
            if tries: self.ui.ask('auto.daily.no', ['next'])
            self.ui.ask('auto.on', ['next'])
            a = self.ui.ask('auto.daily', ['yes', 'no', 'dark'])
            if a == 'dark': raise Turn('dark')
            if a == 'yes': break
        else: raise Halt('auto.daily.never')
        if self.ledger.holds(LATER) == list(LATER[:2]): self.ledger.prove('daily')           # else: a card that was made again in a folder that knows nothing
        self.ui.ask('auto.done', ['menu'], keep=KEEP[self.apart()]); return 'menu'

    # --- away with it
    def remove(self):
        self.source(); self.ui.ask('auto.remove', ['next'], ready=READY['remove', self.one()])
        if not (self.one() and (self.note('started') or 'rescue' in self.ledger.holds(FIRST))) and self.ui.ask('auto.have.rescue', ['have', 'make']) == 'make': self.again_rescue(menu=False)
        flash, path = self.check(CONFIRM); self.take(flash, path, remove=True)
        if flash == 'SDOFF': return 'auto.go'
        if flash not in ('SD-ON', 'HALF'): raise Halt('auto.remove.nothing')
        self.track(WRITE)
        if self.ui.ask('auto.full', ['yes', 'no']) != 'yes' or self.ui.ask('auto.word.remove', ['yes', 'no']) != 'yes': return 'menu'
        self.put('remove'); return self.follow('remove')

    def removed(self):
        """A removal card was started: the check card says what came of it. A removal that failed never leads to the install card."""
        maybe = self.note('removing') == 'maybe'; flash, path = self.check(CONFIRM); self.take(flash, path, remove=flash != 'SDOFF')
        if flash == 'SDOFF' or maybe and flash == 'SD-ON': return 'menu'
        if flash == 'STOCK': self.note('removing', None)
        elif flash == 'HALF': self.note('removing', None); self.note('barred', 'removal')
        raise Halt('auto.remove.failed')

    # --- the camera is dark
    def unknown(self):
        """A dark camera, in a folder that knows of no write: which help it needs. None is the ordinary one. Two questions, so that one wrong press does not take the battery out of a camera that writes; and a frozen ordinary camera is not told to stay on."""
        ever, such = self.ui.ask('auto.ever', ['never', 'maybe']), self.ui.ask('auto.dark.which', ['no', 'maybe'])
        if ever == 'never' and such == 'no': return None
        if such == 'no' and self.ui.ask('auto.dark.orange', ['no', 'yes']) == 'no': self.note('ever', True)
        else: self.write({'card': 'any', 'dark': True})                  # from here on every way asks about the light before the battery, also after leaving or closing
        return 'dark'

    def dark(self):
        """From the easiest to the rescue card, in the order of docs/sd-start.md. Writes nothing to the camera, and never leads to Fujifilm's update."""
        ask = self.ui.ask
        if self.writing():
            self.track(WRITE)
            for once in range(2):
                if ask('auto.dark.light', ['light', 'no']) == 'light': return 'light'
                if not once: self.ui.wait('auto.quiet'); self.ui.sleep(QUIET)
        if self.writing(): self.unsure()                      # nobody saw whether it ran
        ask('auto.dark.out', ['next']); self.write(None); self.left = None; ask('auto.dark.charge', ['next'])            # an empty battery looks the same
        if ask('auto.dark.plain', ['yes', 'no']) == 'yes': self.woke(); return {'menu': 'menu', 'check': 'auto.go' if self.note('install') or self.note('removing') else 'auto.check'}[ask('auto.dark.fine', ['check', 'menu'])]
        if ask('auto.dark.fn1', ['yes', 'no']) == 'yes': self.note('dark', 'fn1'); self.told = False; raise self.only()          # Fn1 goes round our starter
        while True:
            if (ask('auto.dark.rescue.one', ['make'] + ['have'] * bool(self.note('there'))) if self.one() else ask('auto.dark.rescue', ['have', 'make'])) == 'make': self.source(); self.put('rescue', dark=True)
            for tries in range(TRIES):
                if tries: ask('auto.again', ['next'])
                self.start(bool(tries))
                if ask('auto.dark.back', ['yes', 'no']) == 'yes':
                    self.note('dark', 'rescue'); self.told = False; a = ask('auto.dark.saved', ['check', 'menu'], over=OVER[self.one()]); return a if a == 'menu' else 'auto.go' if a == 'check' and (self.note('install') or self.note('removing')) else 'auto.' + a
            if ask('auto.dark.stop', ['again', 'menu']) == 'menu': return 'menu'
