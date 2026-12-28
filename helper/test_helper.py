#!/usr/bin/env python3
"""The whole helper with a made-up camera, a folder as the card and made-up card files.  python3 helper/test_helper.py
Nothing here touches a real drive or the net."""
import ctypes, io, json, os, plistlib, random, shutil, socket, ssl, struct, sys, tempfile, threading, types, unittest, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import pack
from xt2helper import alone, card, drives, guide, photo, recipe, screens
sha, R = recipe.sha, random.Random(7)

def exif(model='X-T2', firmware='4.41', make='FUJIFILM', n=0, inner=None):
    """A small JPEG with the EXIF of a camera. inner: the model in the text with the version, if that is another one."""
    entries = [(0x10f, make), (0x110, model), (0x131, f'Digital Camera {inner or model} Ver{firmware}')]; rest, out = b'', struct.pack('<H', len(entries))
    for tag, value in entries:
        value = value.encode() + b'\0'
        if len(value) <= 4: out += struct.pack('<HHI', tag, 2, len(value)) + value.ljust(4, b'\0'); continue
        out += struct.pack('<HHII', tag, 2, len(value), 8 + 6 + 12 * len(entries) + len(rest)); rest += value
    body = b'Exif\0\0II*\0' + struct.pack('<I', 8) + out + bytes(4) + rest
    return b'\xff\xd8\xff\xe1' + struct.pack('>H', len(body) + 2) + body + b'\xff\xda\0\2' + bytes([n]) * 50 + b'\xff\xd9'

UPDATE = bytes(R.randrange(256) for _ in range(3000))                   # in the place of Fujifilm's file
class FakeSources(dict):
    def __init__(self, update): assert update == UPDATE; super().__init__(flash=update, main=b'', second=b'')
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
        self.single = True; self.unmounts = self.formats = self.shots = 0; self.sleeps = {}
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
        c, key = self.camera, self.seen[-1]; c.now += seconds; c.sleeps[key] = c.sleeps.get(key, 0) + 1; self.steps += 1
        if self.steps > 400: raise AssertionError(self.seen[-30:])
        do = self.does.get(key)
        if callable(do): return do(c)
        if key in ('card.in', 'card.help'): c.move('pc')
        elif key.startswith('card.out') or key == 'card.eject' or key == 'card.again' and c.place == 'pc': c.move('table')
        elif key == 'card.again': c.move('pc')

class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.dir, True); self.folder = os.path.join(self.dir, 'helper'); self.builds = os.path.join(self.folder, 'builds'); os.makedirs(self.builds)
        for name in BOOT:
            with open(os.path.join(self.builds, name + '.json'), 'w') as f: json.dump({n: one(d) for n, d in files(name).items()}, f)
        self.camera, self.net = Camera(self.dir), [UPDATE]; self.local, self.wrong = None, []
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
        self.assertEqual(photo.photo(exif()), {'make': 'FUJIFILM', 'model': 'X-T2', 'firmware': '4.41'})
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

class Texts(unittest.TestCase):
    def test_few_words(self):
        """One thing to do on each screen: a short heading, at most two lines, and both languages."""
        for key, s in screens.SCREENS.items():
            for lang in 0, 1:
                self.assertLessEqual(len(s['head'][lang]), 60, key); self.assertLessEqual(len(s['lines']), 2 if key not in ('fuji', 'settings') else 3, key)
                for line in s['lines']: self.assertLessEqual(len(line[lang]), 135, (key, line[lang]))
                for b in s.get('b', {}).values(): self.assertLessEqual(len(b[lang]), 45, (key, b))
    def test_the_line_of_steps_goes_forward(self):
        c = Way('test_good_way_through'); c.setUp(); self.addCleanup(c.doCleanups); steps = []; u = User(c.camera); screen = u.screen
        def note(key, kw, answers=()): steps.append(screens.fill(key, 0, kw, answers, u.least)['step']); screen(key, kw, answers)
        u.screen = note; c.guide(u).run(); steps = [s for s in steps if s >= 0]; self.assertEqual(steps, sorted(steps)); self.assertEqual(set(steps), {0, 1, 2, 3, 4, 5})
    def test_what_is_always_said(self):
        for lang, words in enumerate((('4.41', 'ett kamera', 'Egen risiko', 'PIXEL MAPPING', 'fastvareoppdatering', 'USB'), ('4.41', 'one camera', 'own risk', 'PIXEL MAPPING', 'firmware update', 'USB'))):
            for w in words: self.assertIn(w, ' '.join(f[lang] for f in screens.FOOT))
    def shown(self, key, lang): s = screens.fill(key, lang); return ' '.join([s['head']] + [x['t'] for x in s['lines']])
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
    def test_nothing_that_was_left_out(self):
        """The start without buttons is not here: no text, file or drawing of it. And no path of somebody's computer."""
        said = ''
        for d, folders, names in os.walk(HERE):
            folders[:] = [f for f in folders if f != '__pycache__']
            for n in names:
                if n != os.path.basename(__file__):
                    with open(os.path.join(d, n), encoding='utf-8') as f: said += f.read()
        for w in 'FFAUTO', 'RESCUE', '/home/', '/Users/': self.assertFalse(w in said, w)

if __name__ == '__main__': unittest.main()
