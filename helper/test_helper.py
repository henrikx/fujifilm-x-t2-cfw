#!/usr/bin/env python3
"""The whole helper with a made-up camera, a folder as the card and made-up card files.  python3 helper/test_helper.py
Nothing here touches a real drive or the net."""
import contextlib, ctypes, io, json, os, plistlib, random, re, shutil, socket, ssl, struct, subprocess, sys, tempfile, threading, types, unittest, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import pack
from xt2helper import alone, auto, autoscreens, card, drives, guide, photo, proof, recipe, screens
sha, R = recipe.sha, random.Random(7)

def exif(model='X-T2', firmware='4.41', make='FUJIFILM', n=0, inner=None, serial=None):
    """A small JPEG with the EXIF of a camera. inner: the model in the text with the version, if that is another one."""
    entries = [(0x10f, make), (0x110, model), (0x131, f'Digital Camera {inner or model} Ver{firmware}')]; rest, out = b'', struct.pack('<H', len(entries) + bool(serial)); more = 12 * bool(serial)
    for tag, value in entries:
        value = value.encode() + b'\0'
        if len(value) <= 4: out += struct.pack('<HHI', tag, 2, len(value)) + value.ljust(4, b'\0'); continue
        out += struct.pack('<HHII', tag, 2, len(value), 8 + 6 + 12 * len(entries) + more + len(rest)); rest += value
    if serial: at = 8 + 6 + 12 * len(entries) + more + len(rest); out += struct.pack('<HHII', 0x8769, 4, 1, at); rest += struct.pack('<HHHII', 1, 0xa431, 2, len(serial) + 1, at + 18) + bytes(4) + serial.encode() + b'\0'
    body = b'Exif\0\0II*\0' + struct.pack('<I', 8) + out + bytes(4) + rest
    return b'\xff\xd8\xff\xe1' + struct.pack('>H', len(body) + 2) + body + b'\xff\xda\0\2' + bytes([n]) * 50 + b'\xff\xd9'

UPDATE = bytes(R.randrange(256) for _ in range(3000))                   # in the place of Fujifilm's file
STOCK = UPDATE.ljust(0x1000, b'\xff')                                    # and what it puts in flash
class FakeSources(dict):
    def __init__(self, update): assert update == UPDATE; super().__init__(flash=STOCK, main=b'', second=b'')
BOOT, FFSYS = {'trial': b'the locked program ' * 40 + UPDATE[100:400], 'everyday': b'the ordinary program ' * 40 + UPDATE[500:900]}, b'settings of the memory'
REAL_FFSYS, recipe.FFSYS_SHA = recipe.FFSYS_SHA, sha(FFSYS)
def one(data): return {'size': len(data), 'sha256': sha(data), 'steps': [['o', data.hex()]]}
def files(name): return {'ffboot.bin': BOOT[name], 'ffsys.bin': FFSYS, 'SHA256SUMS': f'{sha(BOOT[name])}  ffboot.bin\n{sha(FFSYS)}  ffsys.bin\n'.encode()}

class Camera:
    """The hands of the user, a camera, and a computer with one card reader. The card is a folder. What a screen asks for is done when its button is pressed."""
    def __init__(self, folder):
        self.root_, self.now, self.place, self.mounted = os.path.join(folder, 'card'), 0, 'table', False
        self.size, self.fs, self.readonly, self.key, self.photo, self.others, self.moves = 32000000000, 'FAT32', False, '/fake/card', exif(), [], []
        os.makedirs(os.path.join(self.root_, 'DCIM', '1')); self.put('DCIM/1/OLD.JPG', b'an old picture'); self.put('letter.txt', b'dear')
        self.single = True; self.unmounts = self.formats = self.shots = 0; self.sleeps, self.slept = {}, {}
    def put(self, name, data):
        path = os.path.join(self.root_, name); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f: f.write(data)
    def format(self): shutil.rmtree(self.root_); os.makedirs(self.root_); self.formats += 1; self.fs, self.single = 'FAT32', True
    def shoot(self):
        self.shots += 1
        if self.photo: self.put(f'DCIM/100_FUJI/DSCF{self.shots:04}.JPG', self.photo)
    def program(self):
        """What starts with the buttons."""
        try: boot = card.read(self.root_, 'ffboot.bin')
        except card.Gone: return None
        return next((n for n in BOOT if BOOT[n] == boot), None)
    # the computer, as drives.system()
    def drives(self):
        here = [drives.Drive(self.key, 'Reader', '', self.size, '', self.fs, self.root_ if self.mounted else None, self.readonly, single=self.single)] if self.place == 'pc' else []
        return self.others + here
    def mount(self, d): self.mounted = True; return True
    def unmount(self, d): self.mounted = False; self.unmounts += 1; return True
    def move(self, to): self.place, self.mounted = to, False; self.moves.append(to)

class Leave(Exception): pass
class User:
    """Reads every screen and presses the button. `does`: {screen: answer, list of answers, or a function}; without one it is the good way through."""
    GOOD = {'look.trial': 'yes', 'look.everyday': 'yes', 'works': 'everyday', 'update.ask': 'fetch', 'menu': 'quit', 'dark.on': 'yes', 'bye': 'quit'}
    def __init__(self, camera, **does): self.camera, self.does, self.seen, self.steps, self.kw = camera, {k.replace('_', '.'): v for k, v in does.items()}, [], 0, {}
    def screen(self, key, kw, answers=()):
        self.seen.append(key); self.kw[key] = kw; self.steps += 1
        if self.steps > 400: raise AssertionError(self.seen[-30:])
        for lang in 0, 1:
            s = screens.fill(key, lang, kw, answers)
            for t in [s['head'], s['more']] + [x['t'] for x in s['lines']]: assert '{' not in t, (key, t)
    def wait(self, key, **kw): self.screen(key, kw)
    def progress(self, part): pass
    def ask(self, key, answers, **kw):
        c = self.camera; self.screen(key, kw, answers); names = [a[0] if isinstance(a, tuple) else a for a in answers]
        do = self.does.get(key)
        if isinstance(do, list): do = do.pop(0) if do else None
        if callable(do): do = do(c)
        if do is None:
            if key == 'format': c.format()
            if key == 'picture' or key == 'photo.none': c.shoot()
            if key in ('slot',): assert c.place == 'table', c.place; c.move('camera')
            if key in ('dark.card', 'notest', 'stilltest', 'date'): c.move('table')
            do = names[0] if key in ('card.which', 'which') else self.GOOD.get(key, 'next' if 'next' in names else names[0])
        assert do in names, (key, do, names)
        return do
    def sleep(self, seconds):
        c, key = self.camera, self.seen[-1]; c.now += seconds; c.sleeps[key] = c.sleeps.get(key, 0) + 1; c.slept[key] = seconds; self.steps += 1
        if self.steps > 400: raise AssertionError(self.seen[-30:])
        do = self.does.get(key)
        if callable(do): return do(c)
        if key in ('card.in', 'card.help'): c.move('pc')
        elif key.startswith('card.out') or key == 'card.eject' or key == 'card.again' and c.place == 'pc': c.move('table')
        elif key == 'card.again': c.move('pc')

class Case(unittest.TestCase):
    CAMERA = Camera
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.dir, True); self.folder = os.path.join(self.dir, 'helper'); self.builds = os.path.join(self.folder, 'builds'); os.makedirs(self.builds)
        for name in BOOT:
            with open(os.path.join(self.builds, name + '.json'), 'w') as f: json.dump({n: one(d) for n, d in files(name).items()}, f)
        self.camera, self.net = self.CAMERA(self.dir), [UPDATE]; self.local, self.wrong = None, []
    def guide(self, user):
        class Finder:
            def look(_): return self.local, self.wrong
        g = guide.Guide(user, self.camera, self.folder, finder=Finder(), sources=FakeSources, clock=lambda: self.camera.now)
        def fetch(url, tell):
            got = self.net.pop(0) if self.net else UPDATE
            if isinstance(got, Exception): raise got
            return got
        g.download, g.want = fetch, sha(UPDATE); return g
    def go(self, **does):
        u = User(self.camera, **does); self.guide(u).run(); return u

class Way(Case):
    def test_good_way_through(self):
        u = self.go()
        self.assertEqual(self.camera.program(), 'everyday'); self.assertIn('finished', u.seen); self.assertEqual(self.camera.formats, 1)
        order = [u.seen.index(k) for k in ('welcome', 'nevers', 'prepare', 'settings', 'format', 'picture', 'card.in', 'card.which', 'update.ask', 'card.writing', 'card.out.trial', 'slot', 'keys', 'look.trial', 'works', 'card.out.everyday', 'look.everyday', 'finished')]
        self.assertEqual(order, sorted(order)); self.assertEqual(u.seen.count('card.which'), 2)
        self.assertEqual(sorted(card.listing(self.camera.root_)), ['DCIM/100_FUJI/DSCF0001.JPG', 'SHA256SUMS', 'ffboot.bin', 'ffsys.bin'])
    def test_first_card_is_the_locked_one(self):
        u = self.go(works='menu'); self.assertEqual(self.camera.program(), 'trial'); self.assertNotIn('card.out.everyday', u.seen)
    def test_the_everyday_card_is_not_offered_before_the_trial_worked(self):
        for look in 'no', 'dark':
            offered = []; u = User(self.camera, look_trial=lambda c: look, never='menu', dark_on='yes', dark_good='menu'); ask = u.ask
            def watch(key, answers, **kw): offered.extend(answers if key == 'menu' else ()); return ask(key, answers, **kw)
            u.ask = watch; self.guide(u).run(); self.assertIn('trial', offered); self.assertNotIn('everyday', offered); self.assertNotEqual(self.camera.program(), 'everyday')
            shutil.rmtree(os.path.join(self.folder, 'mine')); self.camera.move('table')
    def test_goes_on_where_it_was(self):
        self.go(works='menu'); u = self.go(menu=['works', 'quit']); self.assertNotIn('welcome', u.seen); self.assertNotIn('format', u.seen); self.assertEqual(self.camera.program(), 'everyday')
    def test_pictures_taken_in_the_meantime_stay(self):
        self.go(works='menu')
        for n in range(20): self.camera.put(f'DCIM/100_FUJI/DSCF1{n:03}.JPG', exif(n=n))
        self.go(menu=['works', 'quit']); self.assertEqual(self.camera.program(), 'everyday'); self.assertEqual(len(card.listing(self.camera.root_)), 24)
    def test_another_everyday_card(self):
        self.go(); self.camera.move('table'); self.camera.format(); self.camera.formats = 0
        u = self.go(menu=['everyday', 'quit'], which='new'); self.assertEqual(self.camera.formats, 1); self.assertEqual(self.camera.program(), 'everyday'); self.assertNotIn('look.trial', u.seen)
    def test_back_goes_one_step_back(self):
        u = self.go(settings=['back', None]); self.assertEqual(u.seen.count('prepare'), 2)
        self.assertEqual(u.seen.count('settings'), 2)
    def test_menu_and_trouble_from_anywhere(self):
        for to, key in ('menu', 'menu'), ('trouble', 'trouble'):
            for where in 'format', 'card.in', 'look.trial', 'card.which':
                left = []
                def once(c, w=where):
                    if not left: left.append(1); raise guide.Go(to)
                    if w == 'format': c.format()
                    if w == 'card.in': c.move('pc'); return
                    return {'format': 'next', 'look.trial': 'yes', 'card.which': c.key}[w]
                u = self.go(**{where.replace('.', '_'): once, 'trouble': 'back'}); self.assertIn(key, u.seen[u.seen.index(where):]); self.assertEqual(u.seen[-1], 'bye')
                shutil.rmtree(os.path.join(self.folder, 'mine'), True); self.camera.move('table')
    def test_a_folder_that_can_not_be_written_to(self):
        """It is said at the start, and what to do; not after half of the way."""
        if os.name == 'nt' or os.geteuid() == 0: self.skipTest('nothing is read-only for this user')
        os.chmod(self.folder, 0o555); self.addCleanup(os.chmod, self.folder, 0o755); u = self.go(folder='quit'); self.assertEqual(u.seen, ['folder'])
        for lang, word in enumerate(('Dokumenter', 'Documents')): self.assertIn(word, screens.fill('folder', lang, u.kw['folder'])['head'])
    def test_newer_and_fujifilm_and_trouble_in_the_menu(self):
        u = self.go(works='menu', menu=['newer', 'fuji', 'trouble', 'quit'], trouble='back', newer='menu', fuji='menu'); self.assertTrue({'newer', 'fuji', 'trouble'} <= set(u.seen))

class Stops(Case):
    def stops(self, key, photo_):
        self.camera.photo = photo_; u = self.go(**{key.replace('.', '_'): 'menu'}); self.assertIn(key, u.seen); self.assertNotIn('update.ask', u.seen); self.assertIsNone(self.camera.program()); return u
    def test_wrong_model(self): self.assertEqual(self.stops('stop.model', exif(model='X-T3', firmware='4.41')).kw['stop.model'], {'camera': 'FUJIFILM X-T3'})
    def test_old_firmware(self): self.stops('stop.firmware', exif(firmware='4.40'))
    def test_unknown_firmware(self): self.stops('stop.firmware', exif().replace(b'Digital', b'Digitol'))
    def test_version_of_another_model(self): self.stops('stop.firmware', exif(inner='X-T3'))
    def test_no_picture(self):
        def fix(c): c.photo = exif(); c.shoot(); return 'next'
        self.camera.photo = None; u = self.go(photo_none=fix); self.assertIn('photo.none', u.seen); self.assertIn('finished', u.seen)
    def test_not_formatted(self):
        """Neither other files nor a card full of pictures: the user is sent to the camera, and nothing is deleted."""
        def not_yet(c): return 'next'
        u = self.go(format=[not_yet, None], picture=[lambda c: 'next', None]); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.formats, 1); self.assertIn('finished', u.seen)
    def test_many_pictures(self):
        def many(c): c.format(); [c.put(f'DCIM/1/{n}.JPG', exif(n=n)) for n in range(9)]; return 'next'
        u = self.go(format=[many, None]); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.formats, 2)
    def test_files_of_another_program(self):
        """A card for another start (or an older version of ours) has to be formatted: nothing of it is mixed with ours."""
        for name in 'ffboot.bin', 'FFAUTO.BIN', 'FWUP0010.DAT':
            def other(c): c.format(); c.put(name, b'another'); return 'next'
            u = self.go(format=[other, None], works='menu'); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.program(), 'trial'); shutil.rmtree(os.path.join(self.folder, 'mine')); self.camera.move('table')

class Cards(Case):
    def one_wrong(self, key, set_, fix):
        set_(self.camera)
        def do(c): fix(c); c.move('table'); return 'next'
        u = self.go(**{key.replace('.', '_'): do}, works='menu'); self.assertIn(key, u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_locked(self): self.one_wrong('card.readonly', lambda c: setattr(c, 'readonly', True), lambda c: setattr(c, 'readonly', False))
    def test_wrong_format(self):
        def exfat(c): c.format(); c.fs = 'EXFAT'; return 'next'
        u = self.go(format=[exfat, None], works='menu'); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.formats, 2)
    def test_several_parts(self):
        """The camera would start from the first part only, and the others may be somebody's."""
        def parts(c): c.format(); c.single = False; return 'next'
        u = self.go(format=[parts, None], works='menu'); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.formats, 2); self.assertEqual(self.camera.program(), 'trial')
    def test_no_to_the_drive_writes_nothing(self):
        """A drive that the user did not confirm is not even read."""
        other = os.path.join(self.dir, 'stick'); os.makedirs(other); self.camera.others = [drives.Drive('/fake/stick', 'Stick', 'BACKUP', 16000000000, '', 'FAT32', other)]
        asked = []
        def which(c): asked.append(1); return None if len(asked) < 2 else c.key
        def none(c): asked.append(0); return 'none' if len(asked) == 1 else c.key
        u = self.go(card_which=none, works='menu'); self.assertIn('card.help', u.seen); self.assertEqual(os.listdir(other), []); self.assertEqual(self.camera.program(), 'trial')
    def test_no_card_for_a_long_time(self):
        def slow(c): c.move('pc') if c.now > 60 else None
        u = self.go(card_in=slow, card_help=slow, works='menu'); self.assertIn('card.help', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_changed_for_another_while_asked(self):
        """The card was taken out before the answer: the answer is for nothing."""
        n = []
        def which(c):
            n.append(1)
            if len(n) == 1: c.move('table')
            return c.key
        u = self.go(card_which=which, works='menu'); self.assertEqual(len(n), 2); self.assertEqual(self.camera.program(), 'trial')
    def test_changed_for_another_while_fetching(self):
        """What was looked at before the download is looked at again behind it."""
        def swap(c): c.format(); c.put('letter.txt', b'somebody'); return 'fetch'
        u = self.go(update_ask=swap, works='menu'); self.assertIn('card.format', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_does_not_unmount(self):
        real, self.camera.unmount = self.camera.unmount, lambda d: False
        u = self.go(works='menu'); self.assertIn('card.eject', u.seen); self.assertIn('card.again', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_comes_back_under_another_name(self):
        """Not let go of, taken out, and put in again: some computers then call it something else."""
        self.camera.unmount, did = lambda d: False, []
        def again(c):
            if c.place == 'pc' and not did: c.move('table')
            elif c.place == 'table': did.append(1); c.key = f'/fake/card{len(did)}'; c.move('pc')
        def let_go(c): self.camera.unmount = lambda d: True; return c.key
        u = self.go(card_again=again, card_which=[None, let_go], works='menu'); self.assertEqual(u.seen.count('card.which'), 2); self.assertIn('works', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_leaving_a_card_that_was_not_read_back(self):
        """It must not be used, and the menu does not offer to start from it."""
        def leave(to):
            def f(c): raise guide.Go(to)
            return f
        real = card.fresh
        for to, last in ('menu', 'menu'), ('trouble', 'trouble'):
            self.camera.unmount = lambda d: False; u = self.go(card_again=leave(to), trouble='back'); at = u.seen.index('card.again'); self.assertEqual(u.seen[at + 1:at + 3], ['card.unread', last]); self.assertIsNone(guide.State(os.path.join(self.folder, 'mine'))['made'])
            shutil.rmtree(os.path.join(self.folder, 'mine')); self.camera.move('table'); del self.camera.unmount
        def gone(root, name): raise card.Gone('out')
        card.fresh = gone; self.addCleanup(setattr, card, 'fresh', real); u = self.go(card_gone=leave('menu')); self.assertEqual(u.seen[u.seen.index('card.gone') + 1], 'card.unread')
    def test_leaving_before_anything_was_written(self):
        def leave(c): raise guide.Go('menu')
        self.assertNotIn('card.unread', self.go(card_which=leave).seen)
    def test_taken_out_while_writing(self):
        for times, asked in (1, 0), (2, 1):                    # once is tried again by itself, with the card in
            left, real = [times], card.fresh
            def gone(root, name):
                if left[0] and name == 'ffboot.bin': left[0] -= 1; os.remove(os.path.join(root, name)); raise card.Gone('out')
                return real(root, name)
            card.fresh = gone
            try: u = self.go(works='menu')
            finally: card.fresh = real
            self.assertEqual(u.seen.count('card.gone'), asked); self.assertEqual(self.camera.program(), 'trial'); shutil.rmtree(os.path.join(self.folder, 'mine')); self.camera.move('table')
    def test_full(self):
        real, n = shutil.disk_usage, []
        def usage(p): n.append(1); return real(p)._replace(free=1000 if len(n) == 1 else 10 ** 9)
        card.shutil.disk_usage = usage; self.addCleanup(setattr, card.shutil, 'disk_usage', real); u = self.go(works='menu'); self.assertIn('card.full', u.seen); self.assertEqual(self.camera.program(), 'trial')

class Start(Case):
    def test_keys_did_not_work(self):
        u = self.go(look_trial=['no', 'no', 'yes'], works='menu'); self.assertEqual(u.seen.count('battery'), 2); self.assertEqual(u.seen.count('normal'), 2); self.assertIn('works', u.seen)
    def test_never_starts(self):
        u = self.go(look_trial=['no', 'no', 'no', 'yes'], never='other', works='menu'); self.assertIn('never', u.seen); self.assertEqual(self.camera.formats, 2)
    def test_dark(self):
        for at in 'keys', 'look.trial':
            u = self.go(**{at.replace('.', '_'): ['dark']}, dark_good='menu', dark_on=['no'], dark_still='yes')
            order = [u.seen.index(k) for k in (at, 'dark.battery', 'dark.card', 'dark.on', 'dark.still', 'dark.good')]; self.assertEqual(order, sorted(order)); self.assertNotIn('works', u.seen); shutil.rmtree(os.path.join(self.folder, 'mine')); self.camera.move('table')
    def test_dark_for_good(self): u = self.go(look_trial=['dark'], dark_on='no', dark_still='no', dark_stop='menu'); self.assertIn('dark.stop', u.seen)
    def test_not_the_locked_one(self):
        """ULTRATRACK without TEST at the trial: the lock is not there. The card comes out and is made again."""
        u = self.go(look_trial=['other', 'yes'], **{'else': 'other'}, works='menu'); self.assertIn('notest', u.seen); self.assertEqual(u.seen.count('card.writing'), 2); self.assertIn('works', u.seen)
    def test_still_the_trial_card(self):
        """ULTRATRACK TEST where the everyday card should be."""
        u = self.go(look_everyday=['other', 'yes'], **{'else': 'test'}); self.assertIn('stilltest', u.seen); self.assertEqual(u.seen.count('card.out.everyday'), 2); self.assertIn('finished', u.seen); self.assertEqual(self.camera.program(), 'everyday')
    def test_trying_first_is_the_main_button(self):
        asked = {}; u = User(self.camera); ask = u.ask
        def watch(key, answers, **kw): asked[key] = answers; return ask(key, answers, **kw)
        u.ask = watch; self.guide(u).run(); self.assertEqual(asked['works'], ['menu', 'everyday'])
    def test_settings_gone(self): u = self.go(look_trial=['other'], **{'else': 'date'}, date='menu'); self.assertIn('date', u.seen); self.assertNotIn('works', u.seen)
    def test_everyday_that_does_not_start(self): u = self.go(look_everyday=['no', 'yes']); self.assertIn('normal', u.seen); self.assertIn('finished', u.seen)

class Fetch(Case):
    def test_no_net(self):
        self.net = [OSError('no net'), UPDATE]; u = self.go(update_failed='fetch', works='menu'); self.assertIn('update.failed', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_an_answer_that_makes_no_sense(self):
        """Cut off in the middle, or no HTTP at all: also then the user can try again. From a server on this computer."""
        for said in b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\nabc', b'rubbish\r\n\r\n':
            with socket.create_server(('127.0.0.1', 0)) as s:
                def serve():
                    c, _ = s.accept()
                    with c: c.recv(9999); c.sendall(said)
                t = threading.Thread(target=serve, daemon=True); t.start(); u = User(self.camera, update_failed='fetch', works='menu'); g, n = self.guide(u), []; other = g.download
                def fetch(url, tell):
                    n.append(1); return guide.download(f'http://127.0.0.1:{s.getsockname()[1]}/', tell) if len(n) == 1 else other(url, tell)
                g.download = fetch; g.run(); t.join(5)
            self.assertIn('update.failed', u.seen); self.assertEqual(self.camera.program(), 'trial'); shutil.rmtree(os.path.join(self.folder, 'mine')); shutil.rmtree(os.path.join(self.folder, 'from-fujifilm')); self.camera.move('table')
    def test_wrong_file_that_is_there_already(self):
        def comes(c): self.local = UPDATE
        self.wrong = ['/x/FWUP0010.DAT']; u = self.go(update_ask='self', update_wrong=comes, works='menu'); self.assertEqual(u.kw['update.wrong'], {'files': '/x/FWUP0010.DAT'}); self.assertNotIn('update.self', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_certificates(self):
        """Where Python knows none, the system's own curl fetches; elsewhere, and without curl, the fault stays."""
        class Opener:
            def open(_, request, timeout): raise urllib.error.URLError(ssl.SSLError('no certificates'))
        real, guide.opener = guide.opener, lambda: Opener(); self.addCleanup(setattr, guide, 'opener', real); curl, ran = os.path.join(self.dir, 'System32', 'curl.exe'), []
        def run(command, **kw):
            ran.append(command)
            with open(command[command.index('-o') + 1], 'wb') as f: f.write(UPDATE)
            return types.SimpleNamespace(returncode=0)
        for name, value in ('subprocess', types.SimpleNamespace(run=run, DEVNULL=0, PIPE=0)), ('sys', types.SimpleNamespace(platform='')): self.addCleanup(setattr, guide, name, getattr(guide, name)); setattr(guide, name, value)
        old = os.environ.get('SystemRoot'); os.environ['SystemRoot'] = self.dir; self.addCleanup(lambda: os.environ.pop('SystemRoot') if old is None else os.environ.update(SystemRoot=old))
        for platform in 'linux', 'win32': guide.sys.platform = platform; self.assertRaises(urllib.error.URLError, guide.download, recipe.UPDATE_URL, None)
        os.makedirs(os.path.dirname(curl)); open(curl, 'w').close()
        self.assertEqual(guide.download(recipe.UPDATE_URL, None), UPDATE); self.assertEqual((ran[0][0], ran[0][-1]), (curl, recipe.UPDATE_URL)); self.assertEqual(len(ran), 1)
    def test_wrong_file_from_the_net(self):
        self.net = [b'something else', UPDATE]; u = self.go(update_failed='fetch', works='menu'); self.assertIn('update.failed', u.seen); self.assertEqual(self.camera.program(), 'trial')
        self.assertEqual(os.listdir(os.path.join(self.folder, 'from-fujifilm')), ['FWUP0010.DAT'])
    def test_own_file(self):
        def comes(c): self.local = UPDATE
        self.net = [OSError('never')]; u = self.go(update_ask='self', update_self=comes, works='menu'); self.assertEqual(self.camera.program(), 'trial'); self.assertEqual(len(self.net), 1)
    def test_file_that_is_there_is_not_fetched(self): self.local = UPDATE; u = self.go(works='menu'); self.assertNotIn('update.ask', u.seen); self.assertEqual(self.camera.program(), 'trial')
    def test_real_download(self):
        """What is asked of the net: Fujifilm's address only, a name that says nothing about the user, and never more than the file's size."""
        asked = []
        class Answer(io.BytesIO):
            headers = {'Content-Length': '3000'}
        class Opener:
            def open(_, request, timeout): asked.append((request.full_url, dict(request.header_items()))); return Answer(UPDATE * 2)
        real, guide.opener = guide.opener, lambda: Opener(); self.addCleanup(setattr, guide, 'opener', real)
        size, recipe.UPDATE_SIZE = recipe.UPDATE_SIZE, 3000; self.addCleanup(setattr, recipe, 'UPDATE_SIZE', size)
        part = []; self.assertLessEqual(len(guide.download(recipe.UPDATE_URL, part.append)), 3001); self.assertEqual(asked, [(recipe.UPDATE_URL, {'User-agent': 'Mozilla/5.0'})]); self.assertTrue(recipe.UPDATE_URL.startswith('https://dl.fujifilm-x.com/')); self.assertEqual(max(part), 1)
    def test_no_way_to_another_server(self):
        stay = guide.Stay(); import urllib.request
        r = urllib.request.Request(recipe.UPDATE_URL); self.assertRaises(urllib.error.URLError, stay.redirect_request, r, None, 302, '', {}, 'https://example.com/x'); self.assertRaises(urllib.error.URLError, stay.redirect_request, r, None, 302, '', {}, 'http://dl.fujifilm-x.com/x')
        self.assertIsNotNone(stay.redirect_request(r, None, 302, '', {}, 'https://dl.fujifilm-x.com/x'))

class Files(Case):
    def b(self): b = recipe.Builds(self.builds); b.sources = FakeSources(UPDATE); return b
    def test_foreign_files_are_never_deleted(self):
        c, b = self.camera, self.b()
        for name in 'ffboot.bin', 'FFAUTO.BIN', 'FWUP0010.DAT', 'folder/ffsys.bin', 'letter.txt':
            c.format(); c.put(name, b'somebody else'); self.assertRaises(card.Foreign, card.write, c.root_, b, b.files('trial')); self.assertEqual(card.listing(c.root_), {name: 13})
    def test_only_the_three_files(self):
        self.camera.format(); self.assertRaises(ValueError, card.write, self.camera.root_, self.b(), {'FWUP0010.DAT': UPDATE}); self.assertRaises(ValueError, card.write, self.camera.root_, self.b(), dict(files('trial'), **{'FFAUTO.BIN': b''}))
    def test_one_build_takes_the_place_of_the_other(self):
        c, b = self.camera, self.b(); c.format(); card.write(c.root_, b, b.files('trial')); card.write(c.root_, b, b.files('everyday')); self.assertEqual(c.program(), 'everyday'); self.assertEqual(len(card.listing(c.root_)), 3)
    def test_the_program_comes_last(self):
        """A card that is taken out too early has no whole program without the rest."""
        c, b, wrote = self.camera, self.b(), []; c.format()
        def note(path, mode='r', **kw):
            if 'w' in mode: wrote.append(os.path.basename(path))
            return open(path, mode, **kw)
        card.open = note; self.addCleanup(delattr, card, 'open'); card.write(c.root_, b, b.files('trial')); self.assertEqual(sorted(wrote), sorted(recipe.NAMES)); self.assertEqual(wrote[-1], 'ffboot.bin')
    def test_wrong_byte_is_seen(self):
        c, b = self.camera, self.b(); c.format(); card.write(c.root_, b, b.files('trial')); c.put('ffboot.bin', BOOT['trial'][:-1] + b'x'); self.assertRaises(card.Gone, card.check, c.root_, b, b.files('trial'))
    def test_cut_off_copy_is_ours(self): c, b = self.camera, self.b(); c.format(); c.put('ffboot.bin', BOOT['trial'][:77]); card.write(c.root_, b, b.files('everyday')); self.assertEqual(c.program(), 'everyday')
    def test_damaged_recipes(self):
        with open(os.path.join(self.builds, 'trial.json')) as f: good = json.load(f)
        for change in lambda d: d.pop('ffsys.bin'), lambda d: d.update({'FFAUTO.BIN': one(b'x')}), lambda d: d['ffsys.bin'].update(sha256='0'):
            d = json.loads(json.dumps(good)); change(d)
            with open(os.path.join(self.builds, 'trial.json'), 'w') as f: json.dump(d, f)
            self.assertRaises(recipe.Bad, recipe.Builds, self.builds)
    def test_wrong_update_file(self):
        self.assertRaises(recipe.Bad, recipe.Sources, b'x'); there = os.path.join(self.dir, 'FWUP0010.DAT'); real = recipe.downloads; recipe.downloads = lambda: []; self.addCleanup(setattr, recipe, 'downloads', real)
        with open(there, 'wb') as f: f.write(b'x')
        look = recipe.Finder([self.dir]); self.assertEqual(look.look(), (None, [there]))
    def test_recipe_must_give_the_packed_file(self):
        good = {'size': 8, 'sha256': sha(b'abAAAAcd'), 'steps': [['o', '6162'], ['f', 65, 4], ['c', 'flash', 2, 2]]}; s = {'flash': b'xxcdxx'}
        self.assertEqual(recipe.build(good, s), b'abAAAAcd')
        self.assertRaises(recipe.Bad, recipe.build, dict(good, sha256=sha(b'')), s); self.assertRaises(recipe.Bad, recipe.build, good, {'flash': b'xxcexx'}); self.assertRaises(recipe.Bad, recipe.build, good, {'flash': b'xxc'})
    def test_packing_leaves_nothing_of_the_source(self):
        a = bytes(R.randrange(256) for _ in range(5000)); s = {'flash': a, 'main': a[::-1], 'second': b''}
        data = b'our own bytes' + a[100:900] + b'more' + bytes(100) + a[::-1][50:70] + a[7:14] + b'end'
        r = pack.recipes([data], s, say=lambda t: None)[sha(data)]; self.assertEqual(recipe.build(r, s), data); self.assertLess(sum(len(x[1]) // 2 for x in r['steps'] if x[0] == 'o'), 60)
        for x in r['steps']:
            if x[0] == 'o':
                own = bytes.fromhex(x[1]); self.assertFalse([1 for i in range(len(own) - 7) for t in s.values() if own[i:i + 8] in t])
    def test_unpack(self):
        body = bytes([5]) + b'hello' + bytes([0x80 | 0, 5 << 4 | 12]) + bytes([1]) + b'!'
        self.assertEqual(recipe.unpack(struct.pack('<2I12x', 18, 20 + len(body)) + body, 0), b'hellohellohellohe!')
    def test_photo(self):
        self.assertEqual(photo.photo(exif()), {'make': 'FUJIFILM', 'model': 'X-T2', 'firmware': '4.41', 'camera': ''})
        for bad in b'', b'\xff\xd8', exif()[:60], exif()[:-2], exif().replace(b'Exif', b'Exig'): self.assertRaises(recipe.Bad, photo.photo, bad)

class Drives(unittest.TestCase):
    """What each system says, made up; nothing real is asked."""
    def part(self, **k): return dict({'path': '/dev/sdx1', 'name': 'sdx1', 'type': 'part', 'size': 4000000000, 'fstype': 'vfat', 'fsver': 'FAT32', 'uuid': 'A-B', 'label': None, 'mountpoint': '/run/media/u/x', 'ro': False}, **k)
    def disk(self, *parts, **k): return dict({'path': '/dev/sdx', 'name': 'sdx', 'type': 'disk', 'rm': True, 'size': 4000000000, 'vendor': 'V ', 'model': 'M', 'tran': 'usb', 'children': list(parts)}, **k)
    def linux(self, *disks): s = drives.Linux(); s.look = lambda: list(disks); return s.drives()
    def test_linux_takes_only_removable(self):
        part, disk = self.part, self.disk
        for d, n in (disk(part()), 1), (disk(part(), rm=False), 0), (disk(part(), rm=False, name='mmcblk9'), 0), (disk(part(fsver='FAT16')), 1): self.assertEqual(len(self.linux(d)), n)
        self.assertEqual(self.linux(disk(part(fsver='FAT16')))[0].fs, 'FAT16')
    def test_linux_leaves_out_the_drive_that_the_system_runs_from(self):
        """Also when it shows as a folder of the system, inside an encrypted part, or as one of several places."""
        part, disk = self.part, self.disk
        for where in '/', '/boot', '/boot/efi', '/efi', '/home', '/var', '/var/home', '/var/lib/containers', '/sysroot', '/sysroot/ostree', '/usr', '[SWAP]': self.assertEqual(self.linux(disk(part(), part(mountpoint=where))), [], where)
        inside = lambda where: part(fstype='crypto_LUKS', mountpoint=None, children=[part(type='crypt', fstype='LVM2_member', mountpoint=None, children=[part(type='lvm', fstype='btrfs', mountpoint=where)])])
        self.assertEqual(self.linux(disk(part(mountpoint=None), inside('/var/home'))), []); self.assertEqual(self.linux(disk(part(mountpoint='/run/media/u/x', mountpoints=[None, '/run/media/u/x', '/']))), [])
        self.assertEqual([d.root for d in self.linux(disk(part(mountpoint=None, mountpoints=[None])), disk(part(mountpoints=['/run/media/u/x'])))], [None, '/run/media/u/x'])
    def test_linux_sees_the_parts(self): self.assertEqual([d.single for d in self.linux(self.disk(self.part())) + self.linux(self.disk(self.part(), self.part()))], [True, False, False])
    def test_linux_leaves_out_large_drives(self):
        """By the size of the whole drive, however small its part is."""
        self.assertEqual(self.linux(self.disk(self.part(), size=2000000000000)), []); self.assertEqual(self.linux(self.disk(self.part(), size=64000000000)), []); self.assertEqual(len(self.linux(self.disk(self.part(), size=32010928128))), 1)
    def mac(self, whole, parts=1):
        disk = {'DeviceIdentifier': 'disk9', 'Partitions': [{'DeviceIdentifier': f'disk9s{n}'} for n in range(1, parts + 1)]}
        def run(*command):
            if command[1] == 'list': return plistlib.dumps({'AllDisksAndPartitions': [disk]})
            self.assertEqual(command[:3], ('diskutil', 'info', '-plist')); name = command[3]
            return plistlib.dumps(dict({'DeviceNode': '/dev/disk9', 'MediaName': 'Reader', 'Size': 32000000000}, **whole) if name == 'disk9' else {'DeviceNode': '/dev/' + name, 'FilesystemType': 'msdos', 'FilesystemName': 'MS-DOS FAT32', 'Size': 32000000000, 'MountPoint': '/Volumes/X', 'WritableVolume': True})
        real, drives.run = drives.run, run
        try: return drives.Mac().drives()
        finally: drives.run = real
    def test_mac(self):
        self.assertEqual([(d.key, d.fs, d.root, d.single) for d in self.mac({'RemovableMedia': True})], [('/dev/disk9s1', 'FAT32', '/Volumes/X', True)]); self.assertEqual(len(self.mac({'Removable': True})), 1)
        for no in {}, {'RemovableMedia': False, 'Removable': False}, {'RemovableMedia': True, 'VirtualOrPhysical': 'Virtual'}, {'RemovableMedia': True, 'BusProtocol': 'Disk Image'}, {'RemovableMedia': True, 'SystemImage': True}, {'RemovableMedia': True, 'Size': 64000000000}: self.assertEqual(self.mac(no), [], no)
        self.assertEqual([d.single for d in self.mac({'RemovableMedia': True}, 2)], [False, False])
    def windows(self, kinds, size=32000000000):
        """kinds: {letter: what GetDriveTypeW says}."""
        class Kernel:
            def GetLogicalDrives(_): return sum(1 << ord(x) - 65 for x in kinds)
            def SetThreadErrorMode(_, *a): return 1
            def GetDriveTypeW(_, root): return kinds[root[0]]
            def GetVolumeInformationW(_, root, label, a, serial, b, flags, fs, c): label.value, fs.value, serial._obj.value = 'X', 'FAT32', 7; return 1
            def GetDiskFreeSpaceExW(_, root, a, total, b): total._obj.value = size; return 1
        w = drives.Windows.__new__(drives.Windows); w.c, w.k = ctypes, Kernel(); return w.drives()
    def test_windows(self):
        """1 no volume, 2 removable, 3 hard disk, 4 net, 5 CD, 6 RAM disk."""
        self.assertEqual([(d.key, d.fs) for d in self.windows({'A': 1, 'C': 3, 'D': 5, 'E': 2, 'R': 6, 'Z': 4})], [('E:\\', 'FAT32')]); self.assertEqual(self.windows({'E': 2}, 64000000000), [])

# --- the automatic start
LISTED = {'backup': ['BACKUP.TXT'], 'rescue': ['RESCUE.TXT'], 'check': ['CHECK.TXT', 'FFAUTO.BIN'], 'install': ['INSTALL.TXT'], 'remove': ['REMOVE.TXT'], 'daily': ['FFAUTO.BIN']}
def auto_files(name):
    out = {'ffboot.bin': BOOT['everyday'] if name == 'daily' else b'program ' + name.encode() * 30, 'ffsys.bin': FFSYS}
    out.update({n: n.encode() + name.encode() for n in LISTED[name]}); out['SHA256SUMS'] = ''.join(f'{sha(d)}  {n}\n' for n, d in out.items()).encode(); return out
AUTO_BOOT = {auto_files(n)['ffboot.bin']: n for n in LISTED}

def noise(n): return R.getrandbits(8 * n).to_bytes(n, 'little')
def dump(change=None):
    """The whole flash of a made-up camera."""
    out = bytearray(proof.SIZE); out[:len(STOCK)] = STOCK; out[proof.DEFAULTS:proof.DEFAULTS + 0x20000] = noise(0x20000); out[proof.MARK:proof.MARK + 2] = b'\xaa\xaa'; a = proof.ADJUSTMENTS
    out[a:a + 0x200000] = noise(0x200000); out[a + 0x202:a + 0x204] = b'\x55\xaa'; change and change(out); return bytes(out)
DUMP = []                                                       # made when first asked for
def flash():
    if not DUMP: DUMP.append(dump())
    return DUMP[0]

def result(flash='STOCK', rom=True, accepted=True):
    s = '9AA8EACF' if rom else '12345678'
    return f'FLASH: {flash if rom else "ROM?":5}\r\nBOOT ROM: {"KNOWN" if rom else "NOT KNOWN, STOP"}, {s} {s} 00000000\r\nCARD: FILE {"" if accepted else "NOT "}ACCEPTED, 0490 MS\r\nFLASH CHIP, MAKER: 00000020\r\n'.encode()

LIGHT = {'STOCK': 'blink1', 'SD-ON': 'blink2', 'SDOFF': 'blink3', 'HALF': 'blink4', 'OTHER': 'red_fast', 'READ?': 'red_fast'}
class Auto(Camera):
    """The same with two cards, and with a flash that the cards of the automatic start change. `wrote`: every program that wrote to it."""
    def __init__(self, folder):
        super().__init__(folder); self.second = os.path.join(folder, 'second'); os.makedirs(self.second); self.photo = exif(serial='61A12345')
        self.flash, self.rom, self.accepted, self.light, self.wrote, self.starts, self.on, self.low, self.fails = 'STOCK', True, True, 'none', [], [], None, False, []
        self.two, self.copies = None, []                         # copies: what the next runs of the copy card find in place of flash()
    def other(self): self.root_, self.second = self.second, self.root_; self.move('table')
    def start(self):
        """Switched on with the two buttons."""
        name = AUTO_BOOT.get(open(os.path.join(self.root_, 'ffboot.bin'), 'rb').read()) if self.place == 'camera' and os.path.exists(os.path.join(self.root_, 'ffboot.bin')) else None
        self.starts.append(name); self.on, self.light = name, 'none'; fail = self.fails.pop(0) if self.fails and name in ('install', 'remove') else None
        if name == 'backup': one = self.copies.pop(0) if self.copies else flash() if self.flash == 'STOCK' else flash()[:0x38] + b'\1' + flash()[0x39:]; self.put('FLASH1.BIN', one); self.put('FLASH2.BIN', self.two or one); self.light = 'green_slow'
        if name == 'check': self.put('RESULT.TXT', result(self.flash, self.rom, self.accepted)); self.light = LIGHT[self.flash] if self.rom else 'red_slow'
        if name in ('install', 'remove'):
            if fail == 'low': self.light = 'green_red'
            elif fail == 'never': self.on = None
            elif fail == 'red': self.light = 'red'
            elif fail in ('red_blink', 'orange'): self.light = fail; self.wrote.append(name); self.flash = 'HALF'
            elif name == 'install' and self.flash == 'SDOFF' or name == 'install' and not self.rom: self.light = 'red'
            else: self.wrote.append(name); self.flash = {'install': 'SD-ON', 'remove': 'SDOFF'}[name]; self.light = {'install': 'green', 'remove': 'green_gap'}[name]

class AutoUser(User):
    GOOD = dict(User.GOOD, **{'auto.risk': 'yes', 'auto.have': 'new', 'auto.menu': 'back', 'auto.rescue.look': 'yes', 'auto.word.install': 'yes', 'auto.word.remove': 'yes', 'auto.full': 'yes', 'auto.five': 'yes', 'auto.ordinary': 'yes', 'auto.daily': 'yes', 'auto.dark.plain': 'yes', 'auto.dark.fn1': 'yes', 'auto.sure': 'yes', 'auto.screen': 'yes', 'auto.starts': 'yes', 'auto.ever': 'never', 'auto.backup.agree': 'yes', 'auto.have.rescue': 'have', 'auto.isdaily': 'daily', 'auto.dark.back': 'yes', 'auto.dark.saved': 'menu', 'auto.dark.stop': 'menu', 'auto.dark.light': 'no', 'auto.dark.rescue': 'have', 'auto.half.dark': 'menu', 'auto.sure.notyet': 'yes', 'auto.dark.which': 'no', 'auto.dark.orange': 'no', 'auto.still': 'yes', 'trouble': 'dark'})
    READ = {'green': 'good', 'green_gap': 'good', 'red_blink': 'error', 'red': 'refused', 'green_red': 'battery'}
    hold = swapped = False
    def ask(self, key, answers, **kw):
        c = self.camera
        if self.hold: assert key.startswith('auto.') or key in ('slot', 'card.which', 'card.gone', 'card.unread', 'card.format', 'format', 'picture'), key          # nothing of the ordinary way while the camera may write
        a = super().ask(key, answers, **kw)
        if key in self.does and callable(self.does[key]): return a
        if key == 'auto.keys' and a == 'next': c.start()
        if key.startswith('auto.light') and key not in self.does: a = c.light
        if key.startswith('auto.read') and key not in self.does: a = self.READ.get(c.light, 'dead')
        if key in ('auto.isrescue', 'auto.iscopy') and key not in self.does: c.other()
        if key == 'auto.shot': c.shoot()
        if key == 'auto.dark.rescue' and a == 'have': c.other(); self.swapped = True
        if key in ('auto.dark.saved', 'auto.dark.stop') and self.swapped: c.other(); self.swapped = False
        if key == 'auto.rescue' and a == 'next': c.other()
        if key == 'auto.rescue.photo': c.shoot()
        if key == 'auto.rescue.keep': c.other()
        if key in ('auto.off', 'auto.shot'): c.on = None
        if key == 'auto.ordinary': c.move('table')
        if key in ('auto.dark.out', 'auto.again', 'auto.starts', 'auto.wentoff'): c.on = None; (key != 'auto.again' and c.move('table'))
        names = [x[0] if isinstance(x, tuple) else x for x in answers]; assert a in names, (key, a, names); return a
    def sleep(self, seconds):
        key = self.seen[-1]
        if key.startswith('auto.out') and key not in self.does: self.camera.move('table')
        return super().sleep(seconds)

class AutoCase(Case):
    CAMERA = Auto
    def setUp(self):
        super().setUp(); self.autostart = os.path.join(self.folder, 'autostart'); os.makedirs(self.autostart)
        for name in LISTED:
            with open(os.path.join(self.autostart, name + '.json'), 'w') as f: json.dump({n: one(d) for n, d in auto_files(name).items()}, f)
    def go(self, menu=('auto', 'quit'), ready=True, **does):
        if ready and not os.path.exists(os.path.join(self.folder, 'mine')): User_ = User(self.camera); self.guide(User_).run(); self.camera.move('table')
        u = AutoUser(self.camera, menu=list(menu), **does); self.last = self.guide(u); self.last.run(); return u
    def note(self, name): return self.last.auto.ledger.note(name)

class AutoWay(AutoCase):
    def test_the_whole_way(self):
        u = self.go(); c = self.camera
        self.assertEqual(c.wrote, ['install']); self.assertEqual(c.starts, ['backup', 'rescue', 'check', 'install', 'check']); self.assertEqual(u.seen.count('auto.five'), 5); self.assertIn('auto.done', u.seen)
        order = [u.seen.index(k) for k in ('auto.what', 'auto.undo', 'auto.risk', 'auto.backup', 'auto.backup.good', 'auto.backup.two', 'auto.rescue', 'auto.rescue.look', 'auto.rescue.keep', 'auto.check', 'auto.write', 'auto.full', 'auto.word.install', 'auto.light.install', 'auto.second', 'auto.read.install', 'auto.install.done', 'auto.installed', 'auto.five', 'auto.ordinary', 'auto.daily', 'auto.done')]
        self.assertEqual(order, sorted(order)); self.assertEqual(sorted(n for n in card.listing(c.root_) if not n.startswith('DCIM')), ['FFAUTO.BIN', 'SHA256SUMS', 'ffboot.bin', 'ffsys.bin'])
        self.assertEqual(open(os.path.join(c.root_, 'ffboot.bin'), 'rb').read(), BOOT['everyday']); self.assertIn('RESCUE.TXT', card.listing(c.second))
        saved = [os.path.join(d, n) for d, _, names in os.walk(os.path.join(self.folder, 'mine')) for n in names if n.startswith('FLASH')]; self.assertEqual(len(saved), 2)
        for p in saved: self.assertEqual(open(p, 'rb').read(), flash()); os.name == 'nt' or self.assertEqual(os.stat(p).st_mode & 0o77, 0)
    def test_offered_only_when_the_everyday_card_works(self):
        offered = []
        for does in dict(works='menu'), dict(look_everyday=['no'] * 3, never='menu'), {}:
            u = User(self.camera, **does); ask = u.ask; seen = []
            def watch(key, answers, **kw): seen.extend(answers if key == 'menu' else ()); return ask(key, answers, **kw)
            u.ask = watch; self.guide(u).run(); offered.append('auto' in seen); self.camera.move('table'); shutil.rmtree(os.path.join(self.folder, 'mine'))
        self.assertEqual(offered, [False, False, True])
    def test_no_to_the_risk_leads_nowhere(self):
        u = self.go(auto_risk='no'); self.assertEqual(self.camera.starts, []); self.assertNotIn('auto.backup', u.seen)
    def test_the_risk_is_said_before_anything(self):
        for lang, words in enumerate((('skriver til kameraet', 'blir der', 'ikke starter', 'reparere', 'aldri kjørt', 'knappene'), ('writes to the camera', 'stays', 'not start', 'repair', 'never run', 'buttons'))):
            said = ' '.join(t for k in ('auto.what', 'auto.risk') for t in [screens.fill(k, lang)['head']] + [x['t'] for x in screens.fill(k, lang)['lines']])
            for w in words: self.assertIn(w, said)
    def test_goes_on_where_it_was(self):
        def leave(c): raise guide.Go('menu')
        self.go(auto_rescue=leave); u = self.go(menu=('auto', 'quit'), auto_menu=['go', 'back']); self.assertEqual(u.camera.starts.count('backup'), 1); self.assertNotIn('auto.risk', u.seen); self.assertEqual(self.camera.wrote, ['install'])
    def test_already_installed(self):
        """Known from RESULT.TXT, and led to the everyday card; nothing is written."""
        self.camera.flash = 'SD-ON'; u = self.go(auto_have='already'); self.assertEqual(self.camera.starts, ['check']); self.assertEqual(self.camera.wrote, []); self.assertIn('auto.done', u.seen); self.assertNotIn('auto.five', u.seen)
    def test_installed_and_the_first_way_chosen(self):
        """The copy shows that something is there: the check card comes, not an install card."""
        self.camera.flash = 'SD-ON'; u = self.go(auto_menu=['already', 'back'], menu=('auto', 'auto', 'quit')); self.assertIn('auto.backup.changed', u.seen); self.assertEqual(self.camera.wrote, []); self.assertIn('auto.done', u.seen)
    def test_already_removed(self):
        self.camera.flash = 'SDOFF'; u = self.go(auto_have='already', menu=('auto', 'auto', 'quit'), auto_menu=['go', 'back']); self.assertIn('auto.bar.removed', u.seen); self.assertEqual(self.camera.wrote, []); self.assertNotIn('install', self.camera.starts)
    def test_remove(self):
        self.go(); self.camera.move('table'); u = self.go(menu=('auto', 'auto', 'quit'), auto_menu=['remove', 'go', 'back']); self.assertEqual(self.camera.flash, 'SDOFF'); self.assertEqual(self.camera.wrote, ['install', 'remove']); self.assertIn('auto.bar.removed', u.seen)
    def test_remove_where_nothing_is(self):
        u = self.go(auto_have='already'); self.assertEqual(self.camera.wrote, ['install'])
        self.camera.flash = 'STOCK'; self.camera.wrote = []; self.camera.move('table'); u = self.go(auto_menu=['remove', 'back']); self.assertIn('auto.remove.nothing', u.seen); self.assertEqual(self.camera.wrote, [])
    def test_removal_that_failed_never_opens_the_installation(self):
        self.go(); c = self.camera; c.move('table'); c.fails = ['red_blink']; u = self.go(menu=('auto', 'auto', 'quit'), auto_menu=['remove', 'go', 'back']); self.assertIn('auto.remove.failed', u.seen); self.assertEqual(c.starts.count('install'), 1)
    def test_all_later_cards(self):
        self.go(); c = self.camera
        for what in 'daily', 'check': c.move('table'); u = self.go(auto_menu=[what, 'back']); self.assertEqual(c.wrote, ['install'])
    def test_not_there_without_its_folder(self):
        shutil.rmtree(self.autostart); u = self.go(menu=['quit']); self.assertIsNone(self.last.auto)

class AutoProofs(AutoCase):
    """A proof that is missing or wrong: the install card is not made."""
    def none(self, **does): u = self.go(**does); self.assertNotIn('install', self.camera.starts); self.assertEqual(self.camera.wrote, []); return u
    def test_two_readings_that_differ(self):
        self.camera.two = flash()[:-1] + b'\1'; u = self.none(); self.assertEqual(self.camera.starts, ['backup'] * 3)
    def test_reading_without_the_mark(self):
        saved = DUMP[:] or [flash()]; DUMP[:] = [dump(lambda d: d.__setitem__(proof.MARK, 0))]
        try: self.none()
        finally: DUMP[:] = saved
    HOLES = (0x3890000, 0x38a0000), (0x3950000, 0x39f0000)
    def holes(self, *more, with_=b'\xff'):
        """A copy with adjustments that are empty in two places."""
        d = bytearray(flash())
        for a, b in more or self.HOLES: d[a:b] = with_ * (b - a)
        return bytes(d)
    def test_empty_adjustments_need_a_second_copy(self):
        """After the battery was out, with the same adjustments. What else changes in a camera from one start to the next may be different."""
        one, two = self.holes(), bytearray(self.holes()); two[0x3da0000:0x3da0010] = b'counted another.'; self.camera.copies = [one, bytes(two)]
        u = self.go(); self.assertEqual(self.camera.starts[:3], ['backup', 'backup', 'rescue']); self.assertEqual(self.camera.wrote, ['install']); at = [u.seen.index(k) for k in ('auto.backup.empty', 'auto.backup.agree', 'auto.backup.two')]; self.assertEqual(at, sorted(at))
        for lang, w in enumerate(('batteriet', 'battery')): self.assertIn(w, shown('auto.backup.empty', lang))
    def test_copies_whose_adjustments_differ(self):
        """One byte is enough: no installation, not later either."""
        two = bytearray(self.holes()); two[proof.ADJUSTMENTS_END - 1] ^= 1; self.camera.copies = [self.holes(), bytes(two)]
        u = self.none(menu=('auto', 'auto', 'quit'), auto_menu=['go', 'back']); self.assertEqual(u.seen.count('auto.bar.copies'), 2); self.assertEqual(self.camera.starts, ['backup'] * 2)
    def test_no_to_what_nobody_can_know(self): self.camera.copies = [self.holes()] * 2; self.assertNotIn('auto.rescue', self.none(auto_backup_agree='no').seen)
    ZEROS = (0x3950000, 0x3970000)
    def test_zeros_that_stay_where_they_are(self):
        """As with ff: one copy alone is not enough, and with a second one that agrees the user still has to say yes."""
        d = self.holes(self.ZEROS, with_=b'\0'); self.assertEqual(proof.verdict([(d, d)], STOCK), 'SECOND'); self.camera.copies = [d, d]
        u = self.go(); self.assertEqual(self.camera.starts[:3], ['backup', 'backup', 'rescue']); at = [u.seen.index(k) for k in ('auto.backup.empty', 'auto.backup.agree', 'auto.rescue')]; self.assertEqual(at, sorted(at)); self.assertEqual(self.camera.wrote, ['install']); again(self)
        self.camera.copies = [d, d]; self.assertNotIn('auto.rescue', self.none(auto_backup_agree='no').seen)
    def test_zeros_that_move(self):
        """Moved, longer, or ff the second time: no installation."""
        for other, fill in ((0x3951000, 0x3971000), b'\0'), ((0x3950000, 0x3971000), b'\0'), (self.ZEROS, b'\xff'):
            self.camera.copies = [self.holes(self.ZEROS, with_=b'\0'), self.holes(other, with_=fill)]; u = self.none(); self.assertIn('auto.bar.copies', u.seen); self.assertEqual(self.camera.starts, ['backup'] * 2); again(self)
    def test_zeros_and_no_second_copy(self):
        """The helper is left there: the next time it begins with the first copy again."""
        self.camera.copies = [self.holes(self.ZEROS, with_=b'\0')]; self.assertNotIn('auto.backup.good', self.none(auto_backup_empty=to('menu')).seen); self.assertEqual(self.last.auto.ledger.holds(auto.FIRST), [])
    def test_from_how_much_on_it_is_empty(self):
        A = proof.ADJUSTMENTS + 0x90000; v = lambda d, n=1: proof.verdict([(d, d)] * n, STOCK); d = flash()
        for size, fill, want in (0x7fff, b'\xff', 'GOOD'), (0x8000, b'\xff', 'SECOND'), (0x10000, b'\xff', 'SECOND'), (0x130000, b'\xff', 'SECOND'), (0x7fff, b'\0', 'GOOD'), (0x8000, b'\0', 'SECOND'), (0x10000, b'\0', 'SECOND'): self.assertEqual(v(self.holes((A, A + size), with_=fill)), want, (size, fill))
        for off, size, want in (1, 0x10000, 'SECOND'), (0x4321, 0x10000, 'SECOND'), (1, 0xfffe, 'GOOD'), (0x4000, 0xbfff, 'GOOD'), (0x4000, 0xc000, 'SECOND'):         # wherever it begins; and one reading of the copy card, all of it
            d = bytearray(self.holes((A + off, A + off + size))); d[A + off - 1], d[A + off + size] = 1, 1; self.assertEqual(v(bytes(d)), want, (off, size))
        with open(os.path.join(HERE, '..', 'sdstart', 'program.c'), encoding='utf-8') as f: self.assertIn(f'#define PART {proof.READ:#x}u', f.read())
        d = self.holes((A, A + 0x10000)); self.assertEqual(v(d, 2), 'GOOD'); self.assertEqual(proof.verdict([], STOCK), 'NOT GOOD'); self.assertEqual(proof.verdict([(d, d), (d, d[:-1])], STOCK), 'NOT GOOD')
    def test_the_check_and_the_copy_are_of_the_same_camera(self):
        """One picture after the light, on the same card: two cameras can't be mixed."""
        for n in 0, 1:
            shots = []
            def shot(c):
                shots.append(1)
                if len(shots) == n + 1: c.photo = exif(serial='999')
                c.shoot(); return 'next'
            self.assertIn('auto.camera.other', self.none(auto_shot=shot).seen); self.assertEqual(self.camera.starts[-1], ('backup', 'check')[n]); again(self)
    def test_no_picture_after_the_light(self):
        """An older one says nothing about which camera ran the card."""
        self.assertIn('auto.noshot', self.none(auto_shot=lambda c: 'next', auto_noshot=lambda c: (_ for _ in ()).throw(guide.Go('menu'))).seen); self.assertEqual(self.camera.starts, ['backup'])
    def test_each_proof_is_read_again(self):
        """Sealed as it should be, but the file says something else: no install card."""
        self.go(auto_write=lambda c: (_ for _ in ()).throw(guide.Go('menu'))); a = self.last.auto; L = a.ledger; camera = a.note('camera'); self.assertTrue(a.may_install()); path = a.fresh; good = result()
        def check(data, flash='STOCK'):
            with open(path, 'wb') as f: f.write(data)
            L.prove('check', [path], flash=flash, camera=camera); L.seen.clear(); self.assertTrue(L.all(L_FIRST)); return a.may_install()
        L_FIRST = auto.FIRST; self.assertTrue(check(good)); self.assertTrue(check(result('HALF'), 'HALF'))
        for data, flash_ in (result('HALF'), 'STOCK'), (result('SD-ON'), 'SD-ON'), (result('SDOFF'), 'SDOFF'), (result('OTHER'), 'OTHER'), (result(rom=False), 'STOCK'), (result(accepted=False), 'STOCK'), (good.replace(b' 00000000', b' 00000001'), 'STOCK'), (b'', 'STOCK'): self.assertFalse(check(data, flash_), data)
        seen, = L.paths('rescue')
        for picture, ok in (exif(serial='999'), False), (exif(serial='61A12345', firmware='4.40'), False), (b'x', False), (exif(serial='61A12345'), True):
            with open(seen, 'wb') as f: f.write(picture)
            L.prove('rescue', [seen], camera=camera); self.assertIs(check(good), ok)
        both = L.paths('backup')
        for change, ok in (lambda d: d.__setitem__(proof.MARK, 0), False), (lambda d: d.__setitem__(slice(0x3950000, 0x3960000), b'\xff' * 0x10000), False), (None, True):
            d = bytearray(flash()); change and change(d)
            for one_ in both:
                with open(one_, 'wb') as f: f.write(d)
            L.prove('backup', both, camera=camera); L.prove('rescue', [seen], camera=camera); self.assertIs(check(good), ok)
    def test_rom_known_but_looked_at_with_the_cache_on(self):
        for control in '00000001', '00000004', '00000005':
            with self.assertRaises(recipe.Bad): proof.report(result().replace(b' 00000000', b' ' + control.encode()))
        self.assertTrue(proof.report(result().replace(b' 00000000', b' 00000002'))['rom'])
    def test_a_card_that_gives_something_else_after_it_was_out(self):
        """What counts is what is read after the unmount."""
        c, once, real = self.camera, set(), self.camera.unmount; self.go(menu=['quit']); c.move('table')
        def unmount(d):
            p = os.path.join(c.root_, 'ffboot.bin'); out = real(d)
            if os.path.exists(p):
                data = open(p, 'rb').read()
                if data in AUTO_BOOT and AUTO_BOOT[data] not in once: once.add(AUTO_BOOT[data]); open(p, 'wb').write(data[:-1] + b'?')
            return out
        c.unmount = unmount; self.go(); self.assertEqual(once, {'backup', 'rescue', 'check', 'install', 'daily'}); self.assertNotIn(None, c.starts); self.assertEqual(c.wrote, ['install'])
    def test_a_copy_that_is_not_saved_stays_on_its_card(self):
        """It may be the only one: neither deleted nor led to the formatting, in this part and in the ordinary way."""
        other = bytes(bytearray(flash()[:-4]) + b'only'); a = guide.Guide(User(self.camera), self.camera, self.folder, sources=FakeSources).auto; a.cards.sources = FakeSources(UPDATE)
        self.assertFalse(a.cards.ours('FLASH1.BIN', other)); a.cards.saved = {sha(other)}; self.assertTrue(a.cards.ours('FLASH1.BIN', other))
        for menu, more in (['auto', 'quit'], {}), (['everyday', 'quit'], {'which': 'same'}):
            self.go(menu=['quit']); c = self.camera; c.move('table'); c.put('FLASH1.BIN', other); c.photo = exif(serial='61A12345'); os.path.exists(os.path.join(c.second, 'DCIM')) or (c.other(), c.shoot(), c.other())
            def swap(c): c.other(); self.kept = os.path.join(c.second, 'FLASH1.BIN'); return 'next'
            formats = c.formats; u = self.go(menu=menu, auto_iscopy=swap, auto_rescue=lambda c: (_ for _ in ()).throw(guide.Go('menu')), **more); self.assertIn('auto.iscopy', u.seen); self.assertEqual(open(self.kept, 'rb').read(), other); self.assertEqual(c.formats, formats); again(self)
    def test_the_rescue_card_is_known_everywhere(self):
        """Whatever card is to be made: the rescue card is put away again, not written over."""
        def other(answer): return lambda c: (c.other(), answer)[1]
        u = self.go(auto_word_install=other('yes'), auto_installed=other('next'), auto_ordinary=other('yes')); c = self.camera; self.assertEqual(u.seen.count('auto.isrescue'), 3)
        self.assertEqual(open(os.path.join(c.second, 'ffboot.bin'), 'rb').read(), auto_files('rescue')['ffboot.bin']); self.assertEqual(c.wrote, ['install'])
    def test_backup_lamp_red(self): self.none(auto_light_backup=lambda c: 'red')
    def test_rescue_card_did_not_start(self): u = self.none(auto_rescue_look='no'); self.assertIn('auto.rescue.never', u.seen)
    def test_rescue_without_a_picture(self):
        def none(c): return 'next'
        self.none(auto_rescue_photo=none, photo_none=lambda c: (_ for _ in ()).throw(guide.Go('menu')))
    def test_another_camera(self):
        def swap(c): c.photo = exif(serial='999'); c.shoot(); return 'next'
        self.assertIn('auto.camera.other', self.none(auto_rescue_photo=swap).seen)
    def test_picture_without_a_serial_number(self): self.camera.photo = exif(); self.assertIn('auto.noserial', self.none().seen)
    def test_another_boot_rom(self):
        self.camera.rom = False; u = self.none(menu=('auto', 'auto', 'quit'), auto_menu=['go', 'back']); self.assertEqual(u.seen.count('auto.bar.rom'), 2)
        self.camera.rom = True; self.camera.move('table'); self.none(auto_menu=['go', 'back'])                      # and it stays so
    def test_card_not_accepted(self): self.camera.accepted = False; self.assertIn('auto.notaccepted', self.none().seen)
    def test_unknown_flash(self):
        self.camera.flash = 'OTHER'; self.assertIn('auto.bar.unknown', self.none(auto_have='already').seen)
    def test_a_reading_that_failed(self):
        """It says nothing about what is in the camera: once more, and only then shut, until a check is good again."""
        def keys(*bad):
            n = []
            def f(c): n.append(1); c.flash = 'READ?' if len(n) in bad else 'STOCK' if c.flash == 'READ?' else c.flash; c.start(); return 'next'
            return f
        u = self.go(auto_keys=keys(3)); self.assertIn('auto.unread', u.seen); self.assertNotIn('auto.bar.unread', u.seen); self.assertEqual(self.camera.wrote, ['install']); again(self)
        u = self.none(auto_keys=keys(3, 4)); self.assertIn('auto.bar.unread', u.seen); self.assertEqual(self.note('barred'), 'unread'); self.assertFalse(self.last.auto.may_install()); self.camera.move('table'); self.camera.flash = 'STOCK'
        u = self.go(auto_menu=['go', 'back']); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'check', 'check', 'install', 'check']); self.assertIn('auto.done', u.seen)
    def test_red_twice_and_no_file(self):
        """Another boot ROM, and RESULT.TXT was not written: seen once it may be a wrong press."""
        def drop(c): c.shoot(); p = os.path.join(c.root_, 'RESULT.TXT'); os.path.exists(p) and os.remove(p); return 'next'
        u = self.none(auto_shot=drop, auto_light_check=lambda c: 'red_slow'); self.assertIn('auto.noresult', u.seen); self.assertEqual(self.note('barred'), 'rom')
    def test_light_and_file_disagree(self): self.assertIn('auto.disagree', self.none(auto_light_check=lambda c: 'blink2').seen)
    def test_red_light_seen_wrongly_does_not_shut_it_for_good(self): u = self.none(auto_light_check=lambda c: 'red_slow'); self.assertIn('auto.disagree', u.seen); self.assertIsNone(self.note('barred'))
    def test_no_result(self): self.none(auto_shot=lambda c: (c.shoot(), os.path.exists(os.path.join(c.root_, 'RESULT.TXT')) and os.remove(os.path.join(c.root_, 'RESULT.TXT')), 'next')[2], auto_noresult=lambda c: (_ for _ in ()).throw(guide.Go('menu')))
    def test_result_in_another_form(self):
        def spoil(c): c.shoot(); p = os.path.join(c.root_, 'RESULT.TXT'); os.path.exists(p) and open(p, 'ab').write(b'x'); return 'next'
        self.none(auto_shot=spoil, auto_noresult=lambda c: (_ for _ in ()).throw(guide.Go('menu')))
    def test_wrong_card_comes_back(self):
        """RESULT.TXT counts only beside the check card's own files."""
        def spoil(c):
            c.shoot()
            if os.path.exists(os.path.join(c.root_, 'CHECK.TXT')): c.put('CHECK.TXT', b'another')
            return 'next'
        self.none(auto_shot=spoil, auto_wrongcard=lambda c: (_ for _ in ()).throw(guide.Go('menu')))
    def test_battery_or_word(self): self.none(auto_full='no'); self.camera.move('table'); self.none(auto_menu=['go', 'back'], auto_word_install='no')
    def test_an_old_check_does_not_count(self):
        """After a new start of the helper the check card is run again."""
        def leave(c): raise guide.Go('menu')
        self.go(auto_write=leave); self.assertEqual(self.camera.starts.count('check'), 1); self.camera.move('table'); self.go(auto_menu=['go', 'back']); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'check', 'install', 'check'])
    def test_files_that_were_changed(self):
        """A backup that is gone or changed closes what is behind it, also at the last moment."""
        def spoil(c):
            for d, _, names in os.walk(os.path.join(self.folder, 'mine')):
                for n in names:
                    if n == 'FLASH2.BIN': os.remove(os.path.join(d, n))
            raise guide.Go('menu')
        self.go(auto_write=spoil); self.camera.move('table'); self.assertEqual(self.camera.wrote, []); u = self.go(auto_menu=['go', 'back']); self.assertEqual(self.camera.starts.count('backup'), 2)
    def test_files_that_change_at_the_last_moment(self):
        """While the user types the word: everything is read once more before the install card is made."""
        for name in 'FLASH1.BIN', 'rescue.jpg', 'RESULT-':
            def spoil(c):
                mine = os.path.join(self.folder, 'mine'); path = next(os.path.join(d, n) for d, _, names in os.walk(mine) for n in names if n.startswith(name))
                with open(path, 'r+b') as f: f.seek(40); f.write(b'?')
                return 'yes'
            u = self.none(auto_word_install=spoil, auto_backup=[None, to('menu')], auto_rescue=[None, to('menu')], auto_check=[None, to('menu')]); self.assertIn('auto.word.install', u.seen, name); again(self)
    def test_progress_that_was_edited(self):
        self.go(auto_write=lambda c: (_ for _ in ()).throw(guide.Go('menu'))); p = os.path.join(self.folder, 'mine', 'autostart.json')
        with open(p) as f: d = json.load(f)
        d['notes']['fails'] = 0; d['proofs']['check']['facts']['flash'] = 'HALF'
        with open(p, 'w') as f: json.dump(d, f)
        self.camera.move('table'); u = self.go(auto_light_any='notyet', auto_risk='no'); self.assertEqual(self.last.auto.ledger.holds(self.last.auto.FIRST), [])
        self.assertEqual(u.seen[0], 'auto.light.any'); self.assertIn('auto.risk', u.seen)          # nobody knows any more whether a card that writes is in the camera: so that is asked first
    def test_the_rescue_card_is_not_written_over(self):
        def same(c): return 'next'                              # the second card stays where it is
        def right(c): c.other(); return 'next'
        u = self.go(auto_rescue_keep=same, auto_isrescue=right); self.assertIn('auto.isrescue', u.seen); self.assertIn('RESCUE.TXT', card.listing(self.camera.second)); self.assertEqual(self.camera.wrote, ['install'])
    def test_no_to_the_drive(self):
        """An unconfirmed drive gets nothing."""
        self.go(menu=['quit']); before = card.listing(self.camera.root_); self.go(card_which='none', card_help=lambda c: (_ for _ in ()).throw(guide.Go('menu'))); self.assertEqual(card.listing(self.camera.root_), before)
    def test_the_same_rules_as_the_makers(self):
        sys.path.insert(0, os.path.join(HERE, '..', 'sdstart'))
        try: import backup
        except ImportError: self.skipTest('sdstart is not here')
        finally: del sys.path[0]
        for change in None, lambda d: d.__setitem__(5, 1), lambda d: d.__setitem__(proof.MARK, 0), lambda d: d.__setitem__(proof.ADJUSTMENTS + 0x202, 0), lambda d: d.__setitem__(slice(proof.ADJUSTMENTS, proof.ADJUSTMENTS + 0x20000), d[proof.DEFAULTS:proof.DEFAULTS + 0x20000]), lambda d: d.__setitem__(slice(0x3b00000, 0x3c00000), noise(0x80000) * 2):
            d = dump(change); self.assertEqual(sorted(g for _, g in backup.checks(d, d, STOCK)), sorted(proof.backup(d, d, STOCK).values())); self.assertEqual(backup.empty(d), proof.empty(d))
        d = self.holes(); self.assertTrue(backup.empty(d)); self.assertEqual(backup.empty(d), proof.empty(d))          # what is empty there is so here; here a little more is

def shown(key, lang, kw=()): s = screens.fill(key, lang, kw); return ' '.join([s['head']] + [x['t'] for x in s['lines']])
def again(case): case.doCleanups(); case.setUp()
def to(where): return lambda c: (_ for _ in ()).throw(guide.Go(where))

class AutoTrouble(AutoCase):
    """What is said and offered when something went wrong."""
    def in_trouble(self, menu=('trouble', 'fuji', 'quit'), **does):
        self.camera.move('table'); u = self.go(menu=menu, **dict(dict(auto_dark_plain='no', auto_dark_fn1='no', auto_dark_back='no'), **does)); return u
    def test_a_camera_that_was_written_to(self):
        """It never gets the help of the ordinary way, whatever became of the notes."""
        def half(): self.camera.fails = ['red_blink'] * 2; self.go()
        def removed(): self.go(); self.camera.move('table'); self.go(auto_menu=['remove', 'back']); self.assertEqual(self.camera.flash, 'SDOFF')
        def moved(): self.go(); to_ = os.path.join(self.dir, 'elsewhere'); shutil.move(self.folder, to_); self.folder = to_
        def no_result(): self.go(); [os.remove(os.path.join(self.folder, 'mine', n)) for n in os.listdir(os.path.join(self.folder, 'mine')) if n.startswith('RESULT')]
        def no_ledger(): self.go(); os.remove(os.path.join(self.folder, 'mine', 'autostart.json'))
        def closed(): self.go(auto_light_install=[to('dark'), None], auto_dark_fine='menu')
        for how in half, removed, moved, no_result, no_ledger, closed:
            how(); u = self.in_trouble(auto_light_any='notyet'); self.assertIn('auto.dark.fn1', u.seen, how.__name__); self.assertIn('auto.dark.rescue', u.seen); self.assertEqual([k for k in u.seen if k.startswith('dark.') or k == 'fuji'], [], how.__name__); again(self)
    def test_after_a_move_all_that_was_proven_still_holds(self):
        self.go(); to_ = os.path.join(self.dir, 'elsewhere'); shutil.move(self.folder, to_); self.folder = to_; self.camera.move('table'); self.go(menu=['quit']); self.assertTrue(self.last.auto.ledger.all(auto.LATER)); self.assertEqual(self.last.auto.ledger.holds(auto.FIRST), ['backup', 'rescue'])
    def test_a_folder_that_knows_nothing_asks(self):
        self.camera.flash = 'SD-ON'; u = self.in_trouble(auto_ever='maybe', auto_dark_which='maybe'); self.assertIn('auto.ever', u.seen); self.assertIn('auto.dark.light', u.seen); self.assertIn('auto.dark.rescue', u.seen); u = self.in_trouble(); self.assertNotIn('auto.ever', u.seen); self.assertIn('auto.dark.rescue', u.seen)
        again(self); u = self.in_trouble(dark_on='yes', dark_good='menu'); self.assertIn('auto.ever', u.seen); self.assertIn('dark.battery', u.seen)
    def test_a_good_check_lifts_only_the_bar_that_it_answers(self):
        self.go(menu=['quit']); a = self.last.auto; a.note('agreed', True); a.accepted = True
        for why in 'removal', 'rom', 'removed', 'twice', 'unread': a.note('barred', why); a.take('STOCK', None); self.assertEqual(a.note('barred'), None if why == 'unread' else why)
    def test_idle_says_leave_the_menu_open(self):
        for lang, words in enumerate(('La menyen stå åpen', 'Leave the menu open')): self.assertIn(words, shown('auto.idle', lang))
    def test_nothing_is_claimed_that_the_helper_can_not_know(self):
        for lang, words in enumerate(('ingenting er skrevet|ikke skrevet noe|ingenting er installert|ikke rørt|kan brukes som før|er som før, og', 'nothing was written|written nothing|nothing is installed|not touched|can be used as before|is as it was, and')):
            for key in screens.SCREENS: self.assertIsNone(re.search(words, (shown(key, lang) + ' ' + screens.fill(key, lang)['more']).lower()), key)
    def test_orange_taken_for_green(self):
        """The wrong button for the light, again and again: the letters in the menu decide, and never is it said to switch off."""
        self.camera.fails = ['orange']; off = []
        def hang(c): off.extend(self.user.seen); c.light = 'red_blink'; return 'light'
        real = AutoUser.__init__
        def init(user, *a, **k): real(user, *a, **k); self.user = user
        AutoUser.__init__ = init
        try: u = self.go(auto_light_install='green', auto_hang=hang)
        finally: AutoUser.__init__ = real
        at = off.index('auto.light.install'); self.assertEqual(off[at:], ['auto.light.install', 'auto.second', 'auto.read.install', 'auto.wait', 'auto.light.install', 'auto.second', 'auto.read.install', 'auto.hang']); self.assertIn('auto.failed', u.seen); self.assertGreaterEqual(self.camera.slept['auto.second'], 30)
    def test_which_screen_follows_which_answer(self):
        for lamp, read, screen in ('red_blink', 'error', 'auto.failed'), ('red', 'refused', 'auto.refused'), ('low', 'battery', 'auto.low'), (None, 'good', 'auto.install.done'):
            self.camera.fails = [lamp] if lamp else []; u = self.go(auto_light_install=[None, to('dark')], auto_dark_fine='menu'); at = u.seen.index('auto.read.install'); self.assertEqual(u.seen[at + 1], screen); self.assertEqual({k for k in u.seen[:at + 2]} & {'auto.failed', 'auto.refused', 'auto.low', 'auto.install.done'}, {screen}); again(self)
    def test_the_letters_count_more_than_the_colour(self): self.camera.fails = ['red_blink']; u = self.go(auto_light_install=['green', None]); self.assertIn('auto.failed', u.seen); self.assertLess(u.seen.index('auto.failed'), u.seen.index('auto.half'))
    def test_how_long_is_waited(self):
        self.assertEqual((auto.ORANGE, auto.QUIET, auto.TRIES, auto.STARTS), (30, 60, 3, 5)); self.camera.fails = ['never']; n = []
        def light(c): n.append(1); return 'orange' if len(n) == 1 else None if len(n) > 3 else 'none'
        u = self.go(auto_light_install=[light, 'none', 'none', None, None]); self.assertEqual((self.camera.slept['auto.wait'], self.camera.slept['auto.quiet']), (30, 60)); self.assertEqual(self.camera.flash, 'SD-ON')
        for lang in 0, 1: self.assertIn('30', shown('auto.wait', lang)); self.assertIn('30', shown('auto.second', lang)); self.assertIn(('ett minutt', 'a minute')[lang], shown('auto.quiet', lang))
    def test_dark_after_the_install_card(self):
        """Green, switched off, and then no light from the check card: whether the camera starts at all is asked, not taken for granted."""
        n = []
        def light(c): n.append(1); return c.light if len(n) == 1 else 'none'
        u = self.go(auto_light_check=light, auto_starts='no', auto_dark_plain='no', auto_dark_fn1='no', auto_dark_back='no'); self.assertIn('auto.starts', u.seen); self.assertIn('auto.dark.rescue', u.seen); self.assertNotIn('auto.never', u.seen)
    def test_no_light_from_the_install_card(self): self.camera.fails = ['never'] * 3; u = self.go(auto_starts='no', auto_dark_fine='menu'); self.assertIn('auto.dark.out', u.seen); self.assertNotIn('auto.never', u.seen)
    def test_installed_but_this_card_can_not_be_used(self):
        def done(c): c.accepted = False; return 'next'
        u = self.go(auto_install_done=done); self.assertIn('auto.installed.othercard', u.seen); self.assertNotIn('auto.notaccepted', u.seen); self.assertEqual(self.camera.wrote, ['install'])
    def test_removal_does_not_need_an_accepted_card(self): self.go(); c = self.camera; c.move('table'); c.accepted = False; self.go(auto_menu=['remove', 'back']); self.assertEqual(c.wrote, ['install', 'remove'])
    def test_went_off_by_itself(self):
        self.camera.fails = ['orange']; u = self.go(auto_light_install=['orange', 'orange', None], auto_hang='off'); at = u.seen.index('auto.hang'); self.assertEqual(u.seen[at + 1:at + 5], ['auto.sure', 'auto.wentoff', 'auto.starts', 'auto.check'])
        for lang, w in enumerate(('Lad batteriet helt', 'Charge the battery fully')): self.assertIn(w, shown('auto.wentoff', lang))
    def test_dark_with_the_flash_as_from_fujifilm(self):
        """Only the rescue card starts it, and the check card says STOCK, HALF or SD-ON: no install card, and no ordinary starts."""
        for fail, screen in ('never', 'auto.bar.dark'), ('red_blink', 'auto.half.dark'), (None, 'auto.only.rescue'):
            self.camera.fails = [fail] if fail else []; u = self.go(menu=['auto', 'auto', 'quit'], auto_menu=['go', 'back'], auto_light_install=to('dark'), auto_dark_plain='no', auto_dark_fn1='no', auto_dark_saved='check', auto_still='no')
            self.assertIn(screen, u.seen); self.assertEqual(self.camera.starts.count('install'), 1); self.assertNotIn('auto.five', u.seen); again(self)
    def test_a_press_too_much_does_not_skip_the_ordinary_starts(self):
        u = self.go(auto_light_install=[to('menu'), 'notyet']); self.assertEqual(u.seen.count('auto.five'), 5); again(self)
        self.camera.fails = ['red_blink'] * 2; u = self.go(auto_light_install=[to('menu'), 'notyet'] * 2); self.assertEqual(self.note('fails'), 0); self.assertEqual(u.seen.count('auto.once'), 1); self.assertEqual(self.camera.starts.count('install'), 3)          # half before the second one, half after it: nobody can say that it failed
    def test_the_card_was_not_started_and_that_is_no_failure(self):
        self.camera.fails = ['never'] * 2; self.go(auto_light_install=[to('menu'), 'notyet'] * 2); self.assertEqual(self.camera.flash, 'SD-ON'); again(self)
        self.go(); self.camera.move('table'); self.camera.fails = ['never']; u = self.go(auto_menu=['remove', 'back'], auto_light_remove=[to('menu'), 'notyet']); self.assertNotIn('auto.remove.failed', u.seen); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_no_light_and_a_dark_screen(self): self.camera.fails = ['never']; u = self.go(auto_screen='no', auto_dark_fine='menu'); self.assertEqual(u.seen.count('auto.screen'), 1); self.assertIn('auto.dark.light', u.seen); self.assertIn('auto.dark.plain', u.seen)
    def test_notes_deleted_while_a_card_that_writes_is_out(self):
        class Closed(BaseException): pass
        def close(c): raise Closed
        with contextlib.suppress(Closed): self.go(auto_light_install=close)
        os.remove(os.path.join(self.folder, 'mine', 'autostart.json')); u = self.go(menu=['quit'], auto_light_any='green'); self.assertEqual(u.seen[:3], ['auto.light.any', 'auto.second', 'auto.read.any']); self.assertTrue(self.note('ever'))
    def test_the_cards_that_are_to_be_kept_are_known_in_the_ordinary_way(self):
        """The rescue card and the one that starts by itself are not formatted, nor made into something else."""
        self.go(); c = self.camera; formats = c.formats; c.other(); u = self.go(menu=['everyday', 'quit'], which='same'); self.assertIn('auto.isrescue', u.seen); self.assertEqual(c.formats, formats); self.assertIn('RESCUE.TXT', card.listing(c.second)); c.move('table')
        self.assertIn('auto.isdaily', u.seen); self.assertIn('FFAUTO.BIN', card.listing(c.root_)); self.assertEqual(open(os.path.join(c.root_, 'ffboot.bin'), 'rb').read(), BOOT['everyday'])
        c.put('FFAUTO.BIN', b'of another version'); u = self.go(menu=['everyday', 'quit'], which='same'); self.assertIn('auto.isdaily', u.seen); self.assertEqual(c.formats, formats + 1); self.assertIn('auto.daily', u.seen); self.assertEqual(card.read(c.root_, 'FFAUTO.BIN'), auto_files('daily')['FFAUTO.BIN'])
    def test_a_card_that_starts_itself_in_a_new_folder(self):
        """Nothing is known there: the card is made again all the same, and nothing is taken for proven."""
        self.go(); c = self.camera; c.move('table'); mine = os.path.join(self.folder, 'mine'); [(shutil.rmtree if os.path.isdir(p) else os.remove)(p) for p in (os.path.join(mine, n) for n in os.listdir(mine)) if not p.endswith('state.json')]; u = self.go(menu=['everyday', 'quit'], which='same'); self.assertIn('auto.isdaily', u.seen); self.assertIn('FFAUTO.BIN', card.listing(c.root_)); self.assertEqual(self.last.auto.ledger.holds(auto.LATER), [])
    def test_already_there_and_removed_without_a_rescue_card(self):
        self.camera.flash = 'SD-ON'; u = self.go(auto_have='already'); self.assertIn('auto.installed.before', u.seen); self.camera.move('table'); u = self.go(auto_menu=['remove', 'back'], auto_have_rescue='make'); at = [u.seen.index(k) for k in ('auto.have.rescue', 'auto.rescue.look', 'auto.check', 'auto.word.remove')]; self.assertEqual(at, sorted(at)); self.assertEqual(self.camera.flash, 'SDOFF')
    def test_half_in_the_middle_of_a_removal(self): self.go(); c = self.camera; c.move('table'); c.flash = 'HALF'; u = self.go(auto_menu=['remove', 'back']); self.assertIn('auto.half.remove', u.seen); self.assertNotIn('auto.half', u.seen); self.assertEqual(c.flash, 'SDOFF')

    def test_an_empty_battery_is_no_fault(self):
        """In the second ordinary start; charged, all goes on. And a camera that nothing was written to is not told what it did not do."""
        u = self.go(auto_five=['yes', 'no'], auto_dark_plain='no', auto_dark_fn1='no', auto_dark_back='no'); at = [u.seen.index(k) for k in ('auto.dark.out', 'auto.dark.charge', 'auto.dark.plain')]; self.assertEqual(at, sorted(at)); self.assertIsNone(self.note('dark')); self.camera.move('table')
        u = self.go(auto_menu=['go', 'back']); self.assertIn('auto.done', u.seen); again(self)
        self.go(menu=['trouble', 'quit'], auto_ever='maybe', auto_dark_plain='no', auto_dark_fn1='no', auto_dark_back='no'); self.assertIsNone(self.note('dark'))
    def test_what_was_dark_starts_again(self):
        """Once only the rescue card did it. The user says that it starts as usual: all five starts are seen again."""
        u = self.go(auto_five=['yes', 'yes', 'yes', 'no'], auto_dark_plain='no', auto_dark_fn1='no'); self.assertEqual(self.note('dark'), 'rescue'); self.camera.move('table')
        u = self.go(auto_menu=['go', 'back'], auto_still='no'); self.assertIn('auto.only.rescue', u.seen); self.assertNotIn('auto.five', u.seen)
        u = self.go(auto_menu=['go', 'back']); self.assertEqual(u.seen.count('auto.five'), 5); self.assertIn('auto.done', u.seen); self.assertIsNone(self.note('dark')); self.assertEqual(self.camera.wrote, ['install'])
    def test_starts_only_with_fn1(self):
        u = self.go(auto_five=['yes', 'no'], auto_dark_plain='no', auto_dark_fn1='yes'); self.assertIn('auto.only.fn1', u.seen); self.assertNotIn('auto.dark.fine', u.seen); self.camera.move('table')
        u = self.go(auto_menu=['go', 'back'], auto_still='no'); self.assertIn('auto.only.fn1', u.seen); self.assertNotIn('auto.daily', u.seen)
        for lang, words in enumerate((('Hold Fn1', 'Meld fra', 'Behold redningskortet'), ('Hold Fn1', 'Report it', 'Keep the rescue card'))):
            for w in words: self.assertIn(w, shown('auto.only.fn1', lang, u.kw['auto.only.fn1']))
    def test_half_and_no_copy_from_before(self):
        """A copy taken now is not of Fujifilm's start: no install card. It can stay so, or be switched off."""
        self.camera.flash = 'HALF'; u = self.go(auto_have='already'); self.assertIn('auto.half.nocopy', u.seen); self.assertNotIn('auto.write', u.seen); self.camera.move('table')
        self.go(auto_menu=['remove', 'back']); self.assertEqual((self.camera.wrote, self.camera.flash), (['remove'], 'SDOFF'))
    def test_a_menu_in_another_language(self):
        """The letters come when it is in English. AF MODE there too: the card has done nothing. Never that it hangs, and never that it is done."""
        u = self.go(auto_read_install=['plain', 'good']); at = u.seen.index('auto.english'); self.assertEqual(u.seen[at + 1:at + 3], ['auto.read.install', 'auto.install.done']); self.assertNotIn('auto.hang', u.seen); again(self)
        self.camera.fails = ['never']; u = self.go(auto_light_install='green', auto_read_install=['plain', 'plain', 'good']); at = u.seen.index('auto.idle'); self.assertEqual(u.seen[at + 1], 'auto.check'); self.assertNotIn('auto.install.done', u.seen[:at]); self.assertNotIn('auto.hang', u.seen); self.assertEqual(self.camera.starts.count('install'), 2)
    def test_a_frozen_ordinary_camera(self):
        """It is not told to stay on before it is asked which card is in it; and who does not know gets out of there."""
        off = lambda seen: [k for k in seen if k.startswith('auto.') and autoscreens.HANDS in screens.SCREENS[k]['lines']]
        u = self.go(menu=['trouble', 'quit'], auto_ever='maybe', auto_dark_fine='menu'); self.assertEqual(off(u.seen), []); self.assertIn('auto.dark.out', u.seen); again(self)
        u = self.go(menu=['trouble', 'quit'], auto_ever='maybe', auto_dark_which='maybe', auto_dark_light='light', auto_light_any='green', auto_read_any='dead', auto_hang_any=['light', 'notyet'], auto_dark_fine='menu'); self.assertNotIn('auto.hang', u.seen); at = u.seen.index('auto.sure.notyet'); self.assertEqual(u.seen[at + 1], 'auto.dark.out'); self.assertNotIn('auto.what', u.seen)
    def test_who_only_had_trouble_is_not_offered_the_installation(self):
        u = self.go(menu=['trouble', 'quit'], auto_ever='maybe', auto_dark_fine='check'); self.assertIn('auto.clean', u.seen); self.assertNotIn('auto.what', u.seen)

class AutoWrites(AutoCase):
    """While the camera may write, and what comes of an install card that did not end well."""
    def leaving(self, key, then='menu'):
        """The helper is ended there, and started again: the pretend user is a new one."""
        class Closed(BaseException): pass
        def close(c): raise Closed
        try: self.go(**{key.replace('.', '_'): close})
        except Closed: pass
    def test_closed_while_it_writes(self):
        self.leaving('auto.light.install'); self.assertEqual(self.camera.wrote, ['install']); u = self.go(menu=['quit'])
        self.assertEqual(u.seen[0], 'auto.light.install'); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'install', 'check']); self.assertIn('auto.done', u.seen)
    def test_no_menu_and_no_ordinary_card_while_it_writes(self):
        n = []
        def light(c):
            n.append(1)
            if len(n) < 4: raise guide.Go(('menu', 'trouble')[len(n) % 2])
            return 'green'
        u = self.go(auto_light_install=light); at = u.seen.index('auto.light.install'); self.assertEqual(u.seen[at:at + 4], ['auto.light.install'] * 4); self.assertEqual(self.camera.starts.count('install'), 1)
    def test_closed_before_it_was_started(self):
        """The card is made, the camera not started: the answer leads back to the check, not to the same card."""
        calls = []
        class Closed(BaseException): pass
        def keys(c):
            calls.append(1)
            if len(calls) == 4: raise Closed
            c.start(); return 'next'
        try: self.go(auto_keys=keys)
        except Closed: pass
        self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check']); self.camera.move('table'); u = self.go(auto_light_install=['notyet', None], menu=['quit']); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'check', 'install', 'check']); self.assertEqual(self.camera.wrote, ['install'])
    def test_orange_for_long(self):
        """Never `off`: it waits, and says to leave it on."""
        busy = lambda c: c.sleeps.get('auto.wait', 0) < 2
        def light(c): return 'orange' if busy(c) else c.light
        u = self.go(auto_light_install=light, auto_read_install=lambda c: 'dead' if busy(c) else 'good', auto_hang='light'); self.assertEqual(u.seen.count('auto.wait'), 2); self.assertIn('auto.hang', u.seen); self.assertEqual(self.camera.wrote, ['install'])
    def test_not_started_is_asked_twice(self):
        self.camera.fails = ['orange']; u = self.go(auto_light_install=[to('menu'), 'notyet', to('dark')], auto_sure_notyet='no', auto_dark_fine='menu', menu=['auto', 'quit']); at = u.seen.index('auto.sure.notyet'); self.assertEqual(u.seen[at - 1:at + 2], ['auto.light.install', 'auto.sure.notyet', 'auto.light.install'])
    def test_closed_before_a_second_install_card_was_started(self):
        """Half before it and half after it: that card has not failed."""
        self.camera.fails = ['red_blink']; self.go(auto_light_install=[None, to('dark')], auto_dark_fine='menu'); self.assertEqual(self.note('fails'), 1); self.camera.flash = 'HALF'; self.camera.starts = []; self.camera.move('table'); u = self.go(auto_menu=['go', 'back']); self.assertNotIn('auto.bar.twice', u.seen); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_battery_low(self): self.camera.fails = ['low']; u = self.go(); self.assertIn('auto.low', u.seen); self.assertEqual(self.camera.wrote, ['install']); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_refused_twice(self):
        self.camera.fails = ['red', 'red']; u = self.go(menu=('auto', 'auto', 'quit'), auto_menu=['go', 'back']); self.assertEqual(self.camera.starts.count('install'), 2); self.assertEqual(self.camera.wrote, []); self.assertIn('auto.bar.twice', u.seen)
    def test_half_is_finished_once(self):
        self.camera.fails = ['red_blink']; u = self.go(); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'install', 'check', 'install', 'check']); self.assertIn('auto.half', u.seen); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_half_twice(self): self.camera.fails = ['red_blink'] * 2; u = self.go(menu=('auto', 'auto', 'quit'), auto_menu=['go', 'back']); self.assertEqual(self.camera.starts.count('install'), 2); self.assertIn('auto.bar.twice', u.seen)
    def test_did_not_start(self):
        """No light, twice looked at: only then switched off and tried again. It is no failure of the card."""
        self.camera.fails = ['never']; u = self.go(auto_sure='yes'); self.assertEqual(u.seen.count('auto.quiet'), 1); self.assertEqual(self.camera.starts.count('install'), 2); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_never_starts(self): self.camera.fails = ['never'] * 3; u = self.go(auto_sure='yes'); self.assertIn('auto.never.wrote', u.seen); self.assertFalse(self.note('fails')); self.assertFalse(self.note('writing'))
    def test_dark_while_it_may_write(self):
        """First the light, twice, then battery before card, then what is in the camera."""
        def light(c): raise guide.Go('dark')
        u = self.go(menu=('auto', 'auto', 'quit'), auto_light_install=[light, None], auto_dark_light='no', auto_dark_fine='menu', auto_menu=['go', 'back'])
        at = [u.seen.index(k) for k in ('auto.dark.light', 'auto.quiet', 'auto.dark.out', 'auto.dark.plain', 'auto.dark.fine')]; self.assertEqual(at, sorted(at)); self.assertEqual(self.camera.starts, ['backup', 'rescue', 'check', 'install', 'check'])
    def test_dark_but_a_light_is_on(self):
        def light(c): raise guide.Go('dark')
        u = self.go(auto_light_install=[light, None], auto_dark_light='light'); self.assertNotIn('auto.dark.out', u.seen); self.assertEqual(self.camera.flash, 'SD-ON')
    def test_dark_for_good(self):
        """As the document says: battery and card out, Fn1 alone, the rescue card. Never the update."""
        self.go(); self.camera.move('table')
        u = self.go(menu=[lambda c: (_ for _ in ()).throw(guide.Go('dark')), 'quit'], auto_dark_plain='no', auto_dark_fn1='no', auto_dark_rescue='have', auto_dark_back='no', auto_dark_stop='menu')
        at = [u.seen.index(k) for k in ('auto.dark.out', 'auto.dark.plain', 'auto.dark.fn1', 'auto.dark.rescue', 'auto.dark.back', 'auto.dark.stop')]; self.assertEqual(at, sorted(at)); self.assertEqual(u.seen.count('auto.dark.back'), 3)
    def test_dark_makes_a_rescue_card_without_the_camera(self):
        self.go(); c = self.camera; c.move('table'); c.format(); shots = c.shots
        u = self.go(menu=[lambda c: (_ for _ in ()).throw(guide.Go('dark')), 'quit'], auto_dark_plain='no', auto_dark_fn1='no', auto_dark_rescue='make', auto_dark_back='yes', auto_dark_saved='menu'); self.assertIn('RESCUE.TXT', card.listing(c.root_)); self.assertNotIn('format', u.seen); self.assertEqual(c.shots, shots)
    def test_after_the_installation_dark_starts(self): u = self.go(auto_five=['yes', 'no'], auto_dark_fine='menu'); self.assertIn('auto.dark.out', u.seen); self.assertNotIn('auto.daily', u.seen)

class AutoOne(AutoCase):
    """The same with one memory card: the rescue card is written over once it has started, and made again when it is wanted."""
    def setUp(self):
        super().setUp(); self.camera.other = lambda: self.fail('there is no other card')
    def go(self, **does): return super().go(**dict(dict(auto_rescue='one'), **does))
    def on(self): return sorted(n for n in card.listing(self.camera.root_) if not n.startswith('DCIM'))
    def dark(self, **does):
        """The user says that the camera is dark, and only the rescue card helps."""
        self.camera.move('table'); return self.go(**dict(dict(menu=[to('dark'), 'quit'], auto_dark_plain='no', auto_dark_fn1='no', auto_dark_rescue_one='make', auto_dark_rescue='make'), **does))
    def test_the_whole_way(self):
        c, over = self.camera, []
        def check(c): over.append((os.path.exists(os.path.join(self.folder, 'mine', 'rescue.jpg')), 'RESCUE.TXT' in card.listing(c.root_))); return 'next'
        formats = []; u = self.go(auto_backup=lambda c: (formats.append(c.formats), 'next')[1], auto_check=check)
        self.assertEqual(over, [(True, True), (True, False)]); self.assertEqual(c.formats, formats[0])             # the picture is saved before the card is written over, and the pictures on it stay
        self.assertEqual(c.starts, ['backup', 'rescue', 'check', 'install', 'check']); self.assertEqual(c.wrote, ['install']); self.assertEqual(self.on(), ['FFAUTO.BIN', 'SHA256SUMS', 'ffboot.bin', 'ffsys.bin'])
        at = [u.seen.index(k) for k in ('auto.rescue', 'auto.rescue.look', 'auto.rescue.photo', 'auto.rescue.over', 'auto.check', 'auto.write', 'auto.done')]; self.assertEqual(at, sorted(at)); self.assertEqual(self.note('cards'), 'one')
        for k in 'auto.isrescue', 'auto.isrescue.any', 'auto.same', 'auto.rescue.keep': self.assertNotIn(k, u.seen)
    def test_the_proof_is_as_strict(self):
        """The rescue card did not start, or its picture is of another camera, or there is none: no check card and no install card."""
        def swap(c): c.photo = exif(serial='999'); c.shoot(); return 'next'
        for does, key in (dict(auto_rescue_look='no'), 'auto.rescue.never'), (dict(auto_rescue_photo=swap), 'auto.camera.other'), (dict(auto_rescue_photo=lambda c: 'next', photo_none=to('menu')), 'photo.none'):
            u = self.go(**does); self.assertIn(key, u.seen); self.assertEqual(self.camera.starts[0], 'backup'); self.assertEqual(set(self.camera.starts[1:]), {'rescue'}); self.assertFalse(self.last.auto.may_install()); self.assertNotIn('rescue', self.last.auto.ledger.holds(auto.FIRST)); again(self)
    def test_the_choice_is_kept(self):
        """Closed after the rescue card has started: it is not asked for again, and the card is written over without a word."""
        self.go(auto_rescue_over=to('menu')); self.assertIn('RESCUE.TXT', self.on()); self.camera.move('table'); u = self.go(auto_menu=['go', 'back'], auto_rescue=lambda c: self.fail('asked again')); self.assertEqual(self.camera.wrote, ['install']); self.assertIn('auto.done', u.seen); self.assertNotIn('auto.isrescue', u.seen)
    def test_the_choice_can_be_changed(self):
        """Two, but the first card again: stopped as before. Then one, when the page comes again. And back to two: from when the other card has started."""
        self.go(auto_rescue=lambda c: 'next', format=lambda c: 'next', picture=lambda c: 'next', auto_same=to('menu')); self.assertEqual(self.note('cards'), 'two'); self.assertEqual(self.camera.starts, ['backup']); self.camera.move('table'); u = self.go(auto_menu=['go', 'back'], auto_rescue_gone='one'); self.assertEqual(self.note('cards'), 'one'); self.assertEqual(self.camera.wrote, ['install']); self.assertNotIn('auto.same', u.seen)
        del self.camera.other; c = self.camera; c.move('table'); self.go(auto_menu=['rescue', 'back'], auto_rescue='next', auto_rescue_look=to('menu')); self.assertEqual(self.note('cards'), 'one'); c.move('table'); c.other(); u = self.go(auto_menu=['rescue', 'back'], auto_rescue='next'); self.assertEqual(self.note('cards'), 'two'); self.assertIn('auto.rescue.keep', u.seen)
        self.assertIn('RESCUE.TXT', card.listing(c.second)); c.move('table'); c.other(); u = self.go(menu=['everyday', 'quit'], which='same'); self.assertIn('auto.isrescue', u.seen)
    def test_two_said_and_the_rescue_card_put_in(self):
        """Stopped as before: what was said counts."""
        def other(c): c.root_, c.second = c.second, c.root_; c.move('table'); return 'next'
        u = self.go(auto_rescue=other, auto_rescue_keep=lambda c: 'next', auto_isrescue=to('menu')); self.assertIn('auto.isrescue', u.seen); self.assertIn('RESCUE.TXT', self.on()); self.assertEqual(self.camera.starts, ['backup', 'rescue'])
    def test_nothing_said_and_the_rescue_card_put_in(self):
        """From another folder: the user is asked, since it may be the only card."""
        self.go(auto_rescue_over=to('menu')); mine = os.path.join(self.folder, 'mine'); shutil.rmtree(mine); c = self.camera; c.move('table'); os.makedirs(mine)
        with open(os.path.join(mine, 'state.json'), 'w') as f: json.dump({'ready': True, 'started': True, 'camera': True}, f)
        self.go(auto_isrescue_any=to('menu')); self.assertIn('RESCUE.TXT', self.on()); self.assertIsNone(self.note('cards')); c.move('table')
        u = self.go(auto_menu=['go', 'back'], auto_isrescue_any='one'); self.assertEqual(u.seen.count('auto.isrescue.any'), 1); self.assertEqual(self.note('cards'), 'one'); self.assertEqual(c.wrote, ['install'])
    def test_the_ordinary_way_may_use_it(self):
        self.go(auto_rescue_over=to('menu')); self.camera.move('table'); u = self.go(menu=['everyday', 'quit'], which='same'); self.assertNotIn('auto.isrescue', u.seen); self.assertEqual(self.on(), ['SHA256SUMS', 'ffboot.bin', 'ffsys.bin'])
    def test_the_kept_rescue_card_is_not_given_up_by_one_press(self):
        """Two cards, and then `I have only one card`: asked once more, and nothing changes before the yes."""
        del self.camera.other; self.go(auto_rescue='next'); c = self.camera; self.assertEqual(self.note('cards'), 'two'); c.move('table'); c.other(); starts = c.starts[:]
        u = self.go(auto_menu=['rescue', 'back'], auto_rescue_gone=to('menu')); self.assertEqual(self.note('cards'), 'two'); self.assertIn('RESCUE.TXT', self.on()); self.assertEqual(c.starts, starts); self.assertNotIn('auto.off', u.seen)
        u = self.go(auto_menu=['rescue', 'back'], auto_rescue_gone='next'); self.assertEqual(self.note('cards'), 'two'); self.assertIn('auto.rescue.keep', u.seen); c.root_, c.second = c.second, c.root_; c.move('table')
        u = self.go(auto_menu=['rescue', 'back'], auto_rescue_gone='one'); self.assertEqual(self.note('cards'), 'one'); self.assertIn('auto.rescue.again', u.seen); c.move('table'); u = self.go(auto_menu=['rescue', 'back']); self.assertNotIn('auto.rescue.gone', u.seen)
        for key in 'auto.rescue.gone', 'auto.isrescue.any':
            for lang in 0, 1: self.assertIn('RESCUE', shown(key, lang), key)
    def test_only_one_after_all(self):
        """Two said, and the first card put in again: the way on is on that page, and it is one card from there."""
        self.camera.other = lambda: None; u = self.go(auto_rescue='next', format=lambda c: 'next', picture=lambda c: 'next', auto_same='one', auto_rescue_gone='one'); self.assertEqual(u.seen.count('auto.same'), 1); self.assertEqual(self.note('cards'), 'one'); self.assertTrue(self.note('started')); self.assertIn('auto.rescue.over', u.seen); self.assertNotIn('auto.rescue.keep', u.seen); self.assertEqual(self.camera.wrote, ['install'])
    def test_two_said_and_only_one_there(self):
        """The rescue card is the only card: the way on is on that page, with the same question once more."""
        del self.camera.other; self.go(auto_rescue='next', auto_rescue_keep=to('menu')); c = self.camera; self.assertEqual(self.note('cards'), 'two'); self.assertIn('RESCUE.TXT', self.on()); c.move('table'); c.other = lambda: None
        u = self.go(auto_menu=['go', 'back'], auto_isrescue='one', auto_rescue_gone='one'); self.assertLess(u.seen.index('auto.isrescue'), u.seen.index('auto.rescue.gone')); self.assertEqual(self.note('cards'), 'one'); self.assertEqual(c.wrote, ['install'])
    def test_no_longer_on_the_card(self):
        """`It is on the card now` goes away with every other card that is made, also in the ordinary way, and with a rescue card that was not read back."""
        c = self.camera; self.go(auto_rescue_over=to('menu')); self.assertTrue(self.note('there')); c.move('table'); self.go(menu=['everyday', 'quit'], which='same'); self.assertFalse(self.note('there'))
        with self.assertRaisesRegex(AssertionError, 'have'): self.dark(auto_dark_rescue_one='have')
        again(self); self.go(auto_rescue_over=to('menu')); self.assertTrue(self.note('there')); real = card.check; self.addCleanup(setattr, card, 'check', real)
        def gone(*_): raise card.Gone('out')
        card.check = gone; self.dark(card_gone=to('menu')); card.check = real; self.assertFalse(self.note('there'))
    def test_two_and_then_one_forgets_where_it_was(self):
        """One, two, and one again: the rescue card may be the other card."""
        del self.camera.other; c = self.camera; self.go(auto_rescue_over=to('menu')); self.assertTrue(self.note('there')); c.move('table'); self.go(auto_menu=['rescue', 'back'], auto_rescue='next', auto_rescue_keep=to('menu')); self.assertEqual(self.note('cards'), 'two')
        c.move('table'); self.go(auto_menu=['rescue', 'back'], auto_rescue_gone='one', card_in=to('menu')); self.assertEqual(self.note('cards'), 'one'); self.assertFalse(self.note('there'))
    def test_dark_with_an_unsaved_copy_on_it(self):
        """It may be the only one: also a dark camera does not get it written over."""
        self.go(auto_check=['next', to('menu')]); c = self.camera; c.put('FLASH1.BIN', noise(proof.SIZE)); before = card.read(c.root_, 'FLASH1.BIN'); u = self.dark(auto_iscopy=to('menu')); self.assertIn('auto.iscopy', u.seen); self.assertEqual(card.read(c.root_, 'FLASH1.BIN'), before); self.assertNotIn('RESCUE.TXT', self.on())
    def test_remove(self):
        """The rescue card has started on this camera: none is made that would be written over right after."""
        self.go(); c = self.camera; c.move('table'); c.starts.clear(); u = self.go(auto_menu=['remove', 'back']); self.assertEqual(c.flash, 'SDOFF'); self.assertEqual(c.starts, ['check', 'remove', 'check'][:len(c.starts)]); self.assertNotIn('auto.have.rescue', u.seen)
        for lang, w in enumerate(('kortleseren', 'card reader')): self.assertIn(w, ' '.join(x['t'] for x in screens.fill('auto.remove', lang, u.kw['auto.remove'])['lines']))
    def test_remove_where_it_never_started(self):
        """Installed from elsewhere: made and started once, and only once."""
        c = self.camera; c.flash = 'SD-ON'; self.go(auto_have='already'); c.move('table'); self.go(auto_menu=['remove', 'back'], auto_have_rescue=to('menu')); self.assertEqual(self.last.ui.seen.count('auto.have.rescue'), 1); self.last.auto.note('cards', 'one'); c.move('table'); u = self.go(auto_menu=['remove', 'back'], auto_have_rescue='make', auto_word_remove='no'); at = [u.seen.index(k) for k in ('auto.have.rescue', 'auto.rescue.look', 'auto.rescue.over', 'auto.check', 'auto.word.remove')]; self.assertEqual(at, sorted(at)); self.assertEqual(c.wrote, [])
        c.move('table'); c.starts.clear(); u = self.go(auto_menu=['remove', 'back']); self.assertNotIn('auto.have.rescue', u.seen); self.assertEqual(c.flash, 'SDOFF'); self.assertNotIn('rescue', c.starts)
    def test_dark_with_each_card_in_hand(self):
        """The rescue card is made on the one card, whatever is on it: nothing is formatted, no picture is wanted, and the pictures stay. `Yes, here it is` is not offered while another of our cards is on it."""
        c = self.camera; stop = lambda key: dict({key: to('menu')})
        for name, does in ('backup', stop('auto_rescue')), ('rescue', stop('auto_rescue_over')), ('check', stop('auto_stock')), ('check', stop('auto_word_install')), ('install', stop('auto_installed')), ('clean', stop('auto_five')), ('daily', stop('auto_daily')), ('remove', None):
            c = self.camera
            if name == 'remove': self.go(); c.move('table'); self.go(auto_menu=['remove', 'back'], auto_check=['next', to('menu')])
            else: self.go(**does)
            pictures = {n for n in card.listing(c.root_) if n.startswith('DCIM')}; formats, shots, offered = c.formats, c.shots, []; c.starts.clear(); wrote = c.wrote[:]
            u = self.dark(); key = 'auto.dark.rescue' if name == 'backup' else 'auto.dark.rescue.one'; self.assertIn(key, u.seen, name); self.assertIn('auto.dark.saved', u.seen); self.assertEqual(c.starts, ['rescue']); self.assertEqual(c.wrote, wrote)
            self.assertIn('RESCUE.TXT', self.on()); self.assertEqual({n for n in card.listing(c.root_) if n.startswith('DCIM')}, pictures); self.assertEqual((c.formats, c.shots), (formats, shots)); again(self); self.camera.other = lambda: self.fail('there is no other card')
    def test_here_it_is_only_when_it_is(self):
        written = ['next', to('menu')]; self.go(auto_check=written[:]); u = self.dark(auto_dark_back='no', auto_dark_stop=[lambda c: (c.move('table'), 'again')[1], 'menu'], auto_dark_rescue_one=['make', 'have']); self.assertEqual(u.seen.count('auto.dark.stop'), 2); self.assertEqual(u.seen.count('auto.out'), 1)
        again(self); self.go(auto_check=written[:])
        with self.assertRaisesRegex(AssertionError, 'have'): self.dark(auto_dark_rescue_one='have')                 # the install card is on it: that answer would start it
    def test_dark_with_foreign_files(self):
        """They are not touched. The camera can't format: the user is told to move them, or take another card."""
        self.go(auto_check=['next', to('menu')]); c = self.camera; c.put('letter.txt', b'dear'); kept = []
        def move(c): kept.append(card.read(c.root_, 'letter.txt')); os.remove(os.path.join(c.root_, 'letter.txt')); return 'next'
        u = self.dark(auto_dark_card=move); self.assertEqual(kept, [b'dear']); self.assertNotIn('card.format', u.seen); self.assertIn('auto.dark.saved', u.seen); self.assertIn('RESCUE.TXT', self.on())
        for key in 'auto.dark.card', 'auto.iscopy':
            for lang, w in enumerate(('datamaskinen', 'computer')): self.assertIn(w, shown(key, lang))
    def test_dark_while_it_may_write(self):
        """First the light, twice, then battery before card, and only then the rescue card."""
        u = self.go(menu=('auto', 'quit'), auto_light_install=[to('dark')], auto_dark_plain='no', auto_dark_fn1='no', auto_dark_rescue_one='make')
        at = [u.seen.index(k) for k in ('auto.dark.light', 'auto.quiet', 'auto.dark.out', 'auto.dark.charge', 'auto.dark.plain', 'auto.dark.fn1', 'auto.dark.rescue.one', 'auto.dark.back')]; self.assertEqual(at, sorted(at)); self.assertEqual(u.seen[:at[2]].count('auto.dark.light'), 2)
    def test_what_is_said(self):
        said = lambda u, key, lang: ' '.join(x['t'] for x in screens.fill(key, lang, u.kw[key])['lines'])
        u = self.go(); again(self); two = self.go_two(); self.assertNotEqual(u.kw['auto.write'], two.kw['auto.write'])
        for lang, w, menu, ready, keep in (0, 'kortleseren', 'menyen', 'Redningskortet ligger klart', 'Behold redningskortet'), (1, 'card reader', 'menu', 'The rescue card lies ready', 'Keep the rescue card'):
            self.assertIn(w, said(u, 'auto.write', lang)); self.assertNotIn(ready, said(u, 'auto.write', lang)); self.assertIn(ready, said(two, 'auto.write', lang)); self.assertIn(menu, said(u, 'auto.done', lang)); self.assertNotIn(keep, said(u, 'auto.done', lang)); self.assertIn(keep, said(two, 'auto.done', lang)); self.assertIn(w, shown('auto.rescue.over', lang))
            self.assertNotIn(('to minnekort', 'two memory cards')[lang], screens.fill('auto.what', lang)['more'])
        for texts in autoscreens.READY, autoscreens.KEEP, autoscreens.USED:
            for both in texts.values():
                for t in both: self.assertLessEqual(len(t), 135, t)
    def go_two(self): del self.camera.other; return AutoCase.go(self)

class Texts(unittest.TestCase):
    def test_few_words(self):
        """One thing to do on each screen: a short heading, at most two lines, and both languages."""
        for key, s in screens.SCREENS.items():
            for lang in 0, 1:
                self.assertLessEqual(len(s['head'][lang]), 60, key); self.assertLessEqual(len(s['lines']), 2 if key not in ('fuji', 'settings', 'format') and not key.startswith('auto.') else 3, key)
                for line in s['lines']: self.assertLessEqual(len(line[lang]), 135, (key, line[lang]))
                for b in s.get('b', {}).values(): self.assertLessEqual(len(b[lang]), 45, (key, b))
    def test_the_line_of_steps_goes_forward(self):
        c = Way('test_good_way_through'); c.setUp(); self.addCleanup(c.doCleanups); steps = []; u = User(c.camera); screen = u.screen
        def note(key, kw, answers=()): steps.append(screens.fill(key, 0, kw, answers, u.least)['step']); screen(key, kw, answers)
        u.screen = note; c.guide(u).run(); steps = [s for s in steps if s >= 0]; self.assertEqual(steps, sorted(steps)); self.assertEqual(set(steps), {0, 1, 2, 3, 4, 5})
    def test_what_is_always_said(self):
        for lang, words in enumerate((('4.41', 'ett kamera', 'Egen risiko', 'PIXEL MAPPING', 'fastvareoppdatering', 'USB'), ('4.41', 'one camera', 'own risk', 'PIXEL MAPPING', 'firmware update', 'USB'))):
            for w in words: self.assertIn(w, ' '.join(f[lang] for f in screens.FOOT))
    def shown(self, key, lang): return shown(key, lang)
    # name: the words of docs/sd-start.md, "The cards", and what program.c does with the lamp, in quarters of a second
    LAMPS = {'green': (('fast', 'grønt'), ('steady', 'green'), 'g' * 16), 'green_gap': (('grønt', 'opphold', '2. sekund'), ('green', 'gap', '2 seconds'), '-ggggggg' * 2), 'orange': (('fast', 'oransje'), ('steady', 'orange'), 'o' * 16), 'green_red': (('grønt', 'rødt', 'etter tur'), ('green', 'red', 'in turn'), 'ggggrrrr' * 2),
             'red': (('fast', 'rødt'), ('steady', 'red'), 'r' * 16), 'red_blink': (('rødt', 'blinker'), ('red', 'blinking'), '-r' * 8), 'red_fast': (('rødt', 'fort'), ('red', 'fast'), '-r' * 8), 'red_slow': (('rødt', '1 sekund på', '1 av'), ('red', '1 second on', '1 off'), '----rrrr' * 2),
             'orange_blink': (('oransje', 'blinker'), ('orange', 'blinking'), '--oo' * 4), 'green_slow': (('grønt', '1 sekund på', '1 av'), ('green', '1 second on', '1 off'), '----gggg' * 2), 'none': (('ingen',), ('no light',), '-' * 16)}
    LAMPS.update({f'blink{n}': ((f'{no} grønn', 'pause'), (f'{en} green', 'pause'), ('g-' * n).ljust(16, '-')) for n, no, en in ((1, 'ett', 'one'), (2, 'to', 'two'), (3, 'tre', 'three'), (4, 'fire', 'four'))})
    def test_the_words_for_each_light(self):
        colours = ('grøn', 'rød', 'oransje'), ('green', 'red', 'orange')
        for name in {n for names in autoscreens.SHOWS.values() for n in names}:
            for lang in 0, 1:
                said = autoscreens.LIGHTS[name][lang].lower()
                for w in self.LAMPS[name][lang]: self.assertIn(w, said + ' ' + said.replace('grønt', 'grønn'), name)
                for c in colours[lang]: self.assertEqual(c in said.replace('blinking', ''), any(c in w for w in self.LAMPS[name][lang]), (name, c))
    def test_every_light_is_drawn(self):
        with open(os.path.join(HERE, 'xt2helper', 'page', 'draw.js'), encoding='utf-8') as f: drawn = f.read().split('X.light = ')[1].split('\n};')[0]
        for name in {n for names in autoscreens.SHOWS.values() for n in names} - {'none'}: self.assertTrue(f"case '{name}'" in drawn or name.startswith('blink') and '^blink' in drawn, name)
    @unittest.skipUnless(shutil.which('node'), 'no node')
    def test_the_drawn_light_is_that_of_the_camera(self):
        """Every light of the table over four seconds, wherever in its round it begins."""
        js = "const X = new Function(require('fs').readFileSync(process.argv[1], 'utf8') + ';return X')(); const o = {}; for (const n of process.argv.slice(2)) o[n] = [...Array(16).keys()].map(k => X.light(n, k / 4 + .125) || '-').join(''); console.log(JSON.stringify(o))"
        out = json.loads(subprocess.run(['node', '-e', js, os.path.join(HERE, 'xt2helper', 'page', 'draw.js'), *self.LAMPS], stdout=subprocess.PIPE, check=True).stdout)
        for name, (_, _, want) in self.LAMPS.items(): self.assertIn(out[name], {want[k:] + want[:k] for k in range(16)}, name)
    HOLD = 'auto.hang', 'auto.wait', 'auto.quiet', 'auto.second', 'auto.light.install', 'auto.light.remove', 'auto.light.any', 'auto.read.install', 'auto.read.remove', 'auto.read.any', 'auto.sure', 'auto.screen', 'auto.dark.light', 'auto.error', 'auto.hang.any', 'auto.sure.notyet', 'auto.english'
    def test_never_told_to_switch_off_while_it_may_write(self):
        """Every mention of the switch, the battery or the card has a `don't` in front of it."""
        said = {key: [shown(key, lang) for lang in (0, 1)] for key in self.HOLD}; said['lost.hold'] = screens.WORDS['lost.hold']
        for key, both in said.items():
            for no, off, text in ('ikke ', r'(?:slå|ta) (?:av|ut)', both[0].lower()), (r"don't ", r'(?:switch|take) (?:off|out|the (?:card|battery) out)', both[1].lower()):
                self.assertTrue(re.search(no + off, text), (key, text)); self.assertEqual(len(re.findall(off, text)), len(re.findall(no + off, text)), (key, text))
        for key in set(self.HOLD) - {'auto.sure', 'auto.error'}: self.assertIn(autoscreens.HANDS, screens.SCREENS[key]['lines'], key)
    def test_what_is_said_after_trouble(self):
        for lang, w in enumerate(('fullt', 'full')):
            for key in 'auto.low', 'auto.wentoff', 'auto.dark.charge': self.assertIn(w, screens.SCREENS[key]['b']['next'][lang])
            for key in 'auto.still', 'auto.unread', 'auto.bar.unread': self.assertIn(('batteriet helt', 'battery fully')[lang], shown(key, lang).replace('lad det helt', 'batteriet helt').replace('charge it fully', 'battery fully'))
        for lang, words in enumerate((('fjernekort', 'Fjernekort'), ('removal card',))):              # a second write, never tried, is no cure
            for key in 'auto.dark.saved', 'auto.only.rescue', 'auto.only.fn1', 'auto.dark.stop', 'auto.bar.dark', 'auto.still':
                for w in words: self.assertNotIn(w, shown(key, lang), key)
                self.assertNotIn('remove', screens.SCREENS[key].get('b', {}))
            for key in 'auto.low', 'auto.failed', 'auto.refused': self.assertNotIn('I:', shown(key, lang))          # they are for both cards
            self.assertLess(shown('auto.starts', lang).lower().index(('slå av', 'switch off')[lang]), shown('auto.starts', lang).index(('ta kortet ut', 'take the card out')[lang]))
            self.assertIn(('Jeg stoler på deg', 'I rely on your word')[lang], shown('auto.backup.agree', lang))
    def test_the_whole_risk_is_in_sight(self):
        """Before the choice, not folded away, on the two screens before the first card."""
        for lang, words in enumerate((('ikke starter', 'reparere', 'aldri kjørt', 'blir der', 'aldri installeres igjen', 'aldri prøvd', 'Fujifilms oppdatering', 'justeringer', 'Ingen har installert', 'denne hjelperen'), ('not start', 'repair', 'never run', 'stays', 'never be installed again', 'never been tried', "Fujifilm's update", 'adjustments', 'Nobody has installed', 'this helper'))):
            said = shown('auto.undo', lang) + ' ' + shown('auto.risk', lang)
            for w in words: self.assertIn(w, said)
    def test_back_to_fujifilm_warns_of_the_update(self):
        for key in 'auto.fuji', 'auto.fuji.maybe':
            for lang, w in enumerate(("Aldri Fujifilms oppdatering", "Never Fujifilm's update")): self.assertIn(w, shown(key, lang))
    def test_what_proves_the_rescue_card(self):
        for lang, w in enumerate(('Ordet RESCUE', 'The word RESCUE')): self.assertIn(w, shown('auto.rescue.photo', lang))
    def test_what_is_set_before_the_first_start(self):
        """All of it in sight, not folded away: the menus are named in English."""
        for lang, words in enumerate((('ENGLISH', 'AUTO POWER OFF', 'Skriv ned', 'C1 til C7'), ('ENGLISH', 'AUTO POWER OFF', 'Write down', 'C1 to C7'))):
            for w in words: self.assertIn(w, self.shown('settings', lang))
    def test_the_right_dial_and_the_right_slot(self):
        """With the front dial, or in the other slot, it does not start."""
        for lang, dials, slot in (0, ('bakre', 'fremre'), 'spor'), (1, ('rear dial', 'front dial'), 'slot'):
            for key in 'keys', 'finished': self.assertIn(dials[0], self.shown(key, lang))
            for key in 'slot', 'format', 'photo.none': self.assertIn(slot + ' 1', self.shown(key, lang))
            self.assertIn(('på baksiden', 'on the back')[lang], screens.SCREENS['keys']['more'][lang]); every = [t for s in screens.SCREENS.values() for t in [s['head'][lang], s.get('more', ('', ''))[lang]] + [x[lang] for x in s['lines']]]
            for t in every:
                self.assertNotIn(dials[1], t.lower())
                for part in t.lower().split(slot + ' 2')[1:]: self.assertTrue(part.startswith((' tomt', ' empty')), t)
        self.assertEqual(screens.WORDS['rear'], ('BAKRE HJUL', 'REAR DIAL'))
        with open(os.path.join(HERE, 'xt2helper', 'page', 'draw.js'), encoding='utf-8') as f: drawn = f.read()
        self.assertIn("dial: ['1', w.rear]", drawn); self.assertIn("w.slot + ' 1'", drawn); self.assertNotIn("w.slot + ' 2'", drawn)
    def test_battery_before_card(self):
        """Off, battery out, card out: the order of the README, everywhere."""
        for key in 'fuji', 'notest', 'stilltest', 'date':
            for lang, words in enumerate((('Slå av', 'batteriet', 'kortet'), ('Switch off', 'battery', 'card'))): head = screens.SCREENS[key]['head'][lang]; at = [head.find(w) for w in words]; self.assertEqual(at, sorted(at), head); self.assertNotIn(-1, at, head)
    def test_size_and_permission_are_said(self):
        for lang in 0, 1: self.assertIn('32 GB', self.shown('card.help', lang)); self.assertIn('Mac', self.shown('card.gone', lang))
    def test_no_path_of_somebodys_computer(self):
        said = ''
        for d, folders, names in os.walk(HERE):
            folders[:] = [f for f in folders if f != '__pycache__']
            for n in names:
                if n != os.path.basename(__file__):
                    with open(os.path.join(d, n), encoding='utf-8') as f: said += f.read()
        for w in '/home/', '/Users/': self.assertFalse(w in said, w)

if __name__ == '__main__': unittest.main()
