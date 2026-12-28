#!/usr/bin/env python3
"""The finished zip (make_helper.py), and the whole way through it over HTTP with the pretend camera of try/.  python3 helper/test_zip.py
XT2_ZIP=... tests another one than work/helper/xt2-helper.zip. Needs the zip, the two builds and Fujifilm's file, see make_helper.py; skipped without. No net, no real drive."""
import json, os, re, subprocess, sys, tempfile, threading, time, unittest, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(HERE, 'try')]; sys.dont_write_bytecode = True
import make_helper, pack
ZIP, UPDATE = os.environ.get('XT2_ZIP') or os.path.join(ROOT, 'work', 'helper', 'xt2-helper.zip'), os.path.join(ROOT, 'firmware', '4.41', 'FWUP0010.DAT')

class Start(unittest.TestCase):
    """What can be said about the files that start it without the systems they are for."""
    def test_windows(self):
        bat = make_helper.content('start-windows.bat'); self.assertEqual(bat.count(b'\n'), bat.count(b'\r\n')); text = bat.decode('ascii'); labels = set(re.findall(r'(?m)^:(\w+)', text))
        self.assertEqual(set(re.findall(r'goto (\w+)', text)) - labels, set()); self.assertEqual(re.findall(r'https?://[^/"\s]+', text), ['https://www.python.org'] * 2)
        ps = next(line for line in text.splitlines() if 'powershell.exe' in line); self.assertLess(ps.index('Invoke-WebRequest'), ps.index('Get-FileHash')); self.assertLess(ps.index('throw'), ps.index('Expand-Archive')); self.assertEqual(ps.count('"') % 2, 0)
        self.assertEqual(len(re.findall(r'PSUM=[0-9a-f]{64}"', text)), 2)
        for line in text.splitlines():
            if 'helper.py' in line: self.assertIn('-I -B', line)
    def test_windows_after_an_attempt_that_failed(self):
        text = make_helper.content('start-windows.bat').decode('ascii'); old = text.index('if exist "python" rmdir /s /q "python"'); self.assertLess(text.index('if exist "%OWN%" goto own'), old); self.assertLess(old, text.index('move "python-new'))
    def test_windows_in_a_folder_that_can_not_be_written_to(self):
        """Found out before Python is looked for, and Python is not what is asked for then."""
        text = make_helper.content('start-windows.bat').decode('ascii'); self.assertLess(text.index('goto readonly'), text.index('py -3')); self.assertEqual(re.findall(r'mkdir .*\|\| goto (\w+)', text), ['readonly', 'readonly'])
        said = text.split(':readonly\r\n')[1].split('goto end')[0]; self.assertIn('Dokumenter', said); self.assertIn('Documents', said); self.assertNotIn('ython', said)
    @unittest.skipIf(os.name == 'nt', 'no sh')
    def test_mac_takes_the_first_python_that_is_new_enough(self):
        text = make_helper.content('start-mac.command').decode(); places = ['/Library/Frameworks/Python.framework/Versions/Current/bin/python3', '/opt/homebrew/bin/python3', '/usr/local/bin/python3', '/usr/bin/python3']
        for ages, tools, used in ('old new none none', 1, '1'), ('new new none none', 1, '0'), ('none old none new', 1, '3'), ('old none new old', 1, '2'), ('old none none new', 0, None), ('old old old old', 1, None), ('none none none none', 1, None):
            with tempfile.TemporaryDirectory() as d:
                def program(name, body):
                    with open(os.path.join(d, name), 'w') as f: f.write('#!/bin/sh\n' + body)
                    os.chmod(os.path.join(d, name), 0o755)
                said = text; program('xcode-select', f'exit {1 - tools}\n')
                for n, age in sorted(enumerate(ages.split()), reverse=True):
                    said = said.replace(places[n], f'{d}/python{n}')
                    if age != 'none': program(f'python{n}', f'case "$*" in *version_info*) exit {int(age == "old")};; esac\necho "used {n} $*"\n')
                program('start-mac.command', said); p = subprocess.run([os.path.join(d, 'start-mac.command'), '--x'], env={'PATH': d + ':/usr/bin:/bin'}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20); out = p.stdout.decode()
                if used: self.assertEqual((out, p.returncode), (f'used {used} -I -B -X utf8 helper.py --x\n', 0), ages)
                else: self.assertNotIn('used', out); self.assertIn('https://www.python.org/downloads/', out); self.assertEqual(p.returncode, 1)
    def test_the_others(self):
        for name in 'start-linux.sh', 'start-mac.command':
            text = make_helper.content(name).decode(); self.assertNotIn('\r', text); self.assertTrue(text.startswith('#!/bin/sh\n')); self.assertNotIn('sudo', text); self.assertEqual(text.count('helper.py'), text.count('-I -B -X utf8 helper.py'))

@unittest.skipUnless(os.path.exists(ZIP) and os.path.exists(UPDATE), 'no zip, or no update file')
class Zip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.dir.cleanup)
        for name in [m for m in sys.modules if m.startswith('xt2helper')]: del sys.modules[name]                 # from here on the zip's own
        import importlib; cls.try_ = importlib.import_module('try'); cls.helper, cls.side, cls.address = cls.try_.begin(cls.dir.name, update=UPDATE, zip=ZIP)
        from xt2helper import recipe, web; cls.recipe, cls.web = recipe, web
        cls.guide = None; started = threading.Event()
        def show(address): cls.guide = address; started.set()
        cls.out = []; cls.thread = threading.Thread(target=lambda: cls.out.append(cls.helper.in_browser(show=show)), daemon=True); cls.thread.start(); started.wait(10)
    def test_1_what_is_in_it(self):
        with zipfile.ZipFile(ZIP) as z: names = {n[len('xt2-helper/'):]: z.read(n) for n in z.namelist()}
        self.assertEqual(set(names), set(make_helper.names()) | {'LICENSE', 'builds/trial.json', 'builds/everyday.json', 'builds/date.txt', 'autostart/GPL-2.txt', 'autostart/LICENSE.txt'} | {f'autostart/{n}.json' for n in make_helper.AUTO}); self.assertFalse([n for n in names if n.upper().endswith(('.BIN', '.DAT', '.JPG'))])
        for n in make_helper.names(): self.assertEqual(names[n], make_helper.content(n), f'{n}: make the zip again')
    def test_1_the_sum_beside_it(self):
        with open(ZIP, 'rb') as f, open(ZIP + '.sha256', encoding='ascii') as g: self.assertEqual(g.read(), f'{self.recipe.sha(f.read())}  {os.path.basename(ZIP)}\n')
    def test_2_none_of_fujifilms_bytes(self):
        with open(UPDATE, 'rb') as f: s = self.recipe.Sources(f.read())
        own = {bytes.fromhex(x[1]) for r in self.cards().recipes.values() for one in r.values() for x in one['steps'] if x[0] == 'o'}
        self.assertGreater(sum(map(len, own)), 10000); self.assertEqual(pack.places(own, s), {})
    def b(self): return self.recipe.Builds(os.path.join(self.dir.name, 'xt2-helper', 'builds'))
    def cards(self): return self.recipe.Cards(os.path.join(self.dir.name, 'xt2-helper', 'autostart'), self.b())
    def test_2_the_licence_of_the_automatic_start(self):
        """The text of the GPL, and the commit that has the source."""
        with zipfile.ZipFile(ZIP) as z: said, gpl = z.read('xt2-helper/autostart/LICENSE.txt').decode(), z.read('xt2-helper/autostart/GPL-2.txt')
        with open(os.path.join(ROOT, 'sdstart', 'GPL-2.txt'), 'rb') as f: self.assertEqual(gpl, f.read())
        commit = re.search(r'/tree/([0-9a-f]{40})/sdstart', said).group(1); self.assertEqual(commit, make_helper.commit())
        for part in 'sdstart', 'card', 'all': self.assertEqual(make_helper.git('rev-parse', f'{commit}:{part}'), make_helper.git('rev-parse', f'HEAD:{part}'))
    def test_3_the_cards_of_the_automatic_start(self):
        c = self.cards()
        with open(UPDATE, 'rb') as f: c.sources = self.recipe.Sources(f.read())
        for name, folder in make_helper.AUTO.items(): self.assertEqual(c.files(name), pack.read(os.path.join(ROOT, 'work', 'sdstart', folder), make_helper.auto_files(name)))
    def test_3_the_rebuilt_files_are_the_builds(self):
        b = self.b()
        with open(UPDATE, 'rb') as f: b.sources = self.recipe.Sources(f.read())
        for name, folder in make_helper.FOLDERS.items(): self.assertEqual(b.files(name), pack.read(os.path.join(ROOT, folder)))
    def test_4_the_whole_way(self):
        import http.client, urllib.parse
        at = urllib.parse.urlsplit(self.guide); c, do = self.try_, self.side.do
        def ask(method, what, body=None):
            h = http.client.HTTPConnection(at.netloc, timeout=30); h.request(method, at.path + what, json.dumps(body) if body is not None else None, {'Content-Type': 'application/json', 'Origin': f'http://{at.netloc}'}); r = h.getresponse(); out = r.read(); h.close(); return r.status, out
        def until(key, seconds=30):
            end = time.time() + seconds
            while time.time() < end:
                s = json.loads(ask('GET', 'state?v=-1')[1])
                if s['screen'] and s['screen']['key'] == key: return s
                time.sleep(0.05)
            raise AssertionError((key, s['screen']))
        def press(key, a='next'):
            s = until(key)
            while not s['open']: s = until(key)
            n = next(i for i, o in enumerate(s['screen']['options']) if o['a'] == a); end = time.time() + 5
            while ask('POST', 'answer', {'n': s['n'], 'a': n})[0] != 200: assert time.time() < end; time.sleep(0.1)
        def camera_on(*held): [do(h) for h in held]; do('switch'); time.sleep(2.1); self.assertTrue(self.side.state()['ready'])
        for key in 'welcome', 'nevers', 'prepare', 'settings': press(key)
        do('card', 'camera'); camera_on(); press('format'); do('format'); do('shutter'); press('picture'); do('switch'); until('card.in')
        for build, shown in ('trial', 'test'), ('everyday', 'ultra'):
            do('card', 'computer'); press('card.which', '/pretend/card'); until('card.out.' + build); do('card', 'table'); do('card', 'camera'); press('slot'); camera_on('dial', 'fn1'); self.assertEqual(self.side.state()['list'], shown)
            press('keys'); press('look.' + build, 'yes'); do('switch')
            if build == 'trial': press('works', 'everyday')
        press('finished', 'menu')
        # --- the start without buttons, all of it, with the cards as they are made from the recipes
        def light(program, wanted): end = time.time() + 20; key = 'auto.light.' + program; until(key); [time.sleep(0.1) for _ in iter(lambda: self.side.state()['light'] != wanted and time.time() < end, False)]; self.assertEqual(self.side.state()['light'], wanted); press(key, wanted)
        def to_pc(): do('card', 'computer'); press('card.which', '/pretend/card')
        def to_camera(program, wanted): until('auto.out', 60); do('card', 'table'); do('card', 'camera'); press('slot'); camera_on('dial', 'fn1'); press('auto.keys'); wanted and light(program, wanted)
        def shoot(): do('shutter'); do('switch')
        def word(key):
            s = until(key)
            while not s['open']: s = until(key)
            time.sleep(0.5); self.assertEqual(ask('POST', 'answer', {'n': s['n'], 'a': 0})[0], 409); self.assertEqual(ask('POST', 'answer', {'n': s['n'], 'a': 0, 'word': s['screen']['word']['yes']})[0], 200)
        press('menu', 'auto'); press('auto.what'); press('auto.undo'); word('auto.risk'); press('auto.have', 'new'); press('auto.backup'); to_pc(); to_camera('backup', 'green_slow'); shoot(); press('auto.shot'); to_pc()
        s = until('auto.backup.empty', 60); self.assertIn('704', s['screen']['lines'][0]['t']); do('battery'); press('auto.backup.empty'); to_camera('backup', 'green_slow'); shoot(); press('auto.shot'); to_pc(); until('auto.backup.agree', 60); press('auto.backup.agree', 'yes')
        until('auto.backup.good', 60); press('auto.backup.good'); press('auto.backup.two'); press('auto.rescue'); until('card.out'); do('card', 'table'); do('change'); do('card', 'camera'); camera_on(); press('format'); do('format'); do('shutter'); press('picture'); do('switch')
        to_pc(); to_camera('rescue', None); self.assertEqual(self.side.state()['menu'], 'rescue'); press('auto.rescue.look', 'yes'); do('shutter'); do('switch'); press('auto.rescue.photo'); to_pc(); until('card.out'); do('change'); press('auto.rescue.keep')
        press('auto.check'); to_pc(); to_camera('check', 'blink1'); shoot(); press('auto.shot'); to_pc(); press('auto.stock'); self.assertEqual(self.side.state()['wrote'], [])
        press('auto.write'); press('auto.full', 'yes'); word('auto.word.install'); to_camera('install', 'green'); self.assertEqual(self.side.state()['wrote'], ['install']); self.assertEqual(self.side.state()['menu'], 'af=I:GOOD'); until('auto.second'); until('auto.read.install', 40); press('auto.read.install', 'good'); do('switch'); press('auto.install.done')
        press('auto.check'); to_pc(); to_camera('check', 'blink2'); shoot(); press('auto.shot'); to_pc(); press('auto.installed'); until('auto.out'); do('card', 'table')
        for n in range(5): camera_on(); self.assertEqual(self.side.state()['list'], 'no-ultra'); press('auto.five', 'yes'); do('switch')
        do('card', 'camera'); camera_on(); press('auto.ordinary', 'yes'); do('switch'); to_pc(); until('auto.out'); do('card', 'table'); do('card', 'camera'); press('slot'); camera_on(); press('auto.on'); self.assertEqual(self.side.state()['list'], 'ultra')
        press('auto.daily', 'yes'); press('auto.done', 'menu'); self.assertEqual(self.side.state()['wrote'], ['install'])
        press('menu', 'quit'); press('bye', 'quit'); self.thread.join(10); self.assertEqual(self.out, [0])

if __name__ == '__main__': unittest.main()
