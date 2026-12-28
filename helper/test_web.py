#!/usr/bin/env python3
"""The page: who is let in, which answers count, and what it shows.  python3 helper/test_web.py"""
import http.client, json, os, subprocess, sys, tempfile, threading, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
from xt2helper import alone, screens, web
from xt2helper.guide import Go

class Client:
    """What the page's script does: asks for the state, and answers."""
    def __init__(self, ui): self.ui, self.host, self.origin = ui, f'127.0.0.1:{ui.port}', f'http://127.0.0.1:{ui.port}'
    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.ui.port, timeout=30); c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in dict({'Host': self.host, 'Origin': self.origin, 'Content-Type': 'application/json'}, **{k.replace('_', '-'): v for k, v in headers.items()}).items():
            if v is not None: c.putheader(k, v)
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b''
        c.putheader('Content-Length', str(len(data))); c.endheaders(data)
        r = c.getresponse(); out = r.read(); self.headers = r.headers; c.close(); return r.status, out
    def state(self, v=-1, **headers): status, out = self.ask('GET', f'/{self.ui.token}/state?v={v}', **headers); assert status == 200, status; return json.loads(out)
    def until(self, test, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            s = self.state()
            if test(s): return s
            time.sleep(0.01)
        raise AssertionError(s)
    def post(self, what, **body): return self.ask('POST', f'/{self.ui.token}/{what}', body)[0]

class Page(unittest.TestCase):
    def setUp(self):
        self.ui = web.Web(1); self.ui.EARLY = 0; self.ui.start(); self.addCleanup(self.ui.close); self.c, self.out = Client(self.ui), []
    def run_(self, f):
        def go():
            try: self.out.append(f())
            except Go as g: self.out.append('go ' + g.to)
        t = threading.Thread(target=go, daemon=True); t.start(); self.addCleanup(t.join, 5); return t
    def test_an_answer_reaches_the_guide(self):
        t = self.run_(lambda: self.ui.ask('welcome', ['next'])); s = self.c.until(lambda s: s['screen'] and s['screen']['options']); self.assertEqual(s['screen']['head'], screens.SCREENS['welcome']['head'][1])
        self.assertEqual(self.c.post('answer', n=s['n'], a=0), 200); t.join(5); self.assertEqual(self.out, ['next'])
    def test_an_old_answer_never_answers_the_next_question(self):
        t = self.run_(lambda: [self.ui.ask('look.trial', ['yes', 'no']) for _ in '12']); s = self.c.until(lambda s: s['n'] == 1); self.c.post('answer', n=1, a=1); self.c.until(lambda s: s['n'] == 2 and s['screen']['options'])
        self.assertEqual(self.c.post('answer', n=1, a=0), 409); self.assertEqual(self.c.post('answer', n=2, a=0), 200); t.join(5); self.assertEqual(self.out, [['no', 'yes']])
    def test_a_double_click_is_too_early_for_the_next(self):
        self.ui.EARLY = 0.3; self.run_(lambda: self.ui.ask('welcome', ['next'])); self.c.until(lambda s: s['n'] == 1); self.assertEqual(self.c.post('answer', n=1, a=0), 409); time.sleep(0.35); self.assertEqual(self.c.post('answer', n=1, a=0), 200)
    def test_only_the_answers_that_are_there(self):
        self.run_(lambda: self.ui.ask('welcome', ['next'])); self.c.until(lambda s: s['n'] == 1)
        for a in -1, 1, True, '0', None, [0]: self.assertEqual(self.c.post('answer', n=1, a=a), 409, a)
        self.assertEqual(self.c.post('answer', n=1, a=0), 200)
    def test_the_way_out(self):
        for to in 'menu', 'trouble':
            for f in lambda: self.ui.ask('format', ['next']), lambda: (self.ui.wait('card.in'), self.ui.sleep(30)), lambda: (self.ui.wait('update.busy'), [self.ui.progress(0.5) or time.sleep(0.01) for _ in range(3000)]):
                t = self.run_(f); time.sleep(0.1); self.assertEqual(self.c.post('go', to=to), 200); t.join(5); self.assertEqual(self.out.pop(), 'go ' + to)
        self.assertEqual(self.c.post('go', to='install'), 409)
    def test_no_way_out_while_a_card_is_written(self):
        """It would only come behind it, as a surprise; so there is no button, and a late click is forgotten."""
        self.ui.wait('card.writing'); self.assertTrue(self.c.state()['busy']); self.assertEqual(self.c.post('go', to='menu'), 409); self.ui.wait('card.out'); self.ui.sleep(0.01)
    def test_a_word_has_to_be_typed(self):
        """Not by the page alone: an answer without the word is no answer."""
        for key in 'auto.risk', 'auto.word.install', 'auto.word.remove':
            t = self.run_(lambda: self.ui.ask(key, ['yes', 'no'])); s = self.c.until(lambda s: s['screen'] and s['screen']['key'] == key and s['open']); word = s['screen']['word']['yes']
            for wrong in None, '', word[:-1], 5: self.assertEqual(self.c.post('answer', n=s['n'], a=0, word=wrong), 409)
            self.assertEqual(self.c.post('answer', n=s['n'], a=0, word=f' {word.lower()} '), 200); t.join(5); self.assertEqual(self.out.pop(), 'yes')
        t = self.run_(lambda: self.ui.ask('auto.risk', ['yes', 'no'])); s = self.c.until(lambda s: s['open']); self.assertEqual(self.c.post('answer', n=s['n'], a=1), 200); t.join(5); self.assertEqual(self.out.pop(), 'no')
    def test_while_the_camera_may_write(self):
        """No way to the menu or to the ordinary trouble page, only to the one for a dark camera; the page says so when the helper is gone too."""
        self.ui.hold = self.ui.dark = True; t = self.run_(lambda: self.ui.ask('auto.light.install', ['green', 'orange'])); s = self.c.until(lambda s: s['open']); self.assertTrue(s['hold'] and s['dark'])
        for to in 'menu', 'trouble': self.assertEqual(self.c.post('go', to=to), 409)
        self.assertEqual(self.c.post('go', to='dark'), 200); t.join(5); self.assertEqual(self.out, ['go dark']); self.ui.dark = False; self.assertEqual(self.c.post('go', to='dark'), 409)
        for lang, no in (0, 'ikke slå av'), (1, "don't switch off"): self.assertIn(no, screens.WORDS['lost.hold'][lang])
    def test_the_line_of_steps_of_the_automatic_start(self):
        self.ui.track, self.ui.least = True, 3; self.ui.wait('card.in'); s = self.c.state(); self.assertEqual((s['steps'], s['screen']['step']), ([x[1] for x in screens.autoscreens.STEPS], 3))
        said = ' '.join(s['foot']); self.assertNotIn('Tried on one camera', said); self.assertIn('never run on a real camera', said); self.assertIn('own risk', said); self.ui.track = False; self.ui.wait('card.in'); self.assertIn('Tried on one camera', ' '.join(self.c.state()['foot']))
    def test_language(self):
        self.ui.language = None; self.ui.wait('card.in'); self.assertEqual(self.c.state(Accept_Language='nb-NO,nb;q=0.9,en;q=0.8')['language'], 0); self.assertEqual(self.c.post('language'), 200); s = self.c.state(); self.assertEqual((s['language'], s['screen']['head']), (1, screens.SCREENS['card.in']['head'][1]))
        self.ui.language = None; self.assertEqual(self.c.state(Accept_Language='de,en;q=0.8')['language'], 1)
    def test_progress(self): self.ui.wait('update.busy'); self.ui.progress(0.42); self.assertEqual(self.c.state()['progress'], 42); self.ui.wait('preparing'); self.assertIsNone(self.c.state()['progress'])
    def test_who_is_let_in(self):
        for change in {'Host': 'localhost'}, {'Host': 'example.com'}, {'Origin': 'http://example.com'}, {'Origin': None}, {'Content-Type': 'text/plain'}: self.assertEqual(self.c.ask('POST', f'/{self.ui.token}/answer', {'n': 1, 'a': 0}, **change)[0], 403, change)
        for path in '/', '/state', '/wrong/state', f'/{self.ui.token}x/state': self.assertEqual(self.c.ask('GET', path)[0], 403, path)
        for path in '../guide.py', '..%2fguide.py', 'state.json', 'page/page.js': self.assertEqual(self.c.ask('GET', f'/{self.ui.token}/{path}')[0], 404, path)
        self.assertEqual(self.c.ask('GET', f'/{self.ui.token}/')[0], 200); self.assertIn("default-src 'none'", self.c.headers['Content-Security-Policy']); self.assertEqual(self.ui.server.server_address[0], '127.0.0.1')
        self.assertEqual(self.c.ask('POST', f'/{self.ui.token}/answer', b'[1]')[0], 400); self.assertEqual(self.c.ask('POST', f'/{self.ui.token}/answer', b'x' * 70000)[0], 403)
    def test_every_drawing_is_there(self):
        with open(os.path.join(HERE, 'xt2helper', 'page', 'draw.js'), encoding='utf-8') as f: drawn = f.read()
        names = set()
        for s in screens.SCREENS.values(): names |= {s['pic']} | set(s.get('pictures', {}).values())
        for n in (names | set(screens.PICTURES.values())) - {''}:
            base, _, arg = n.partition(':'); self.assertRegex(drawn, rf"(?m)^  '?{base}'?: ")
            if base in ('screen', 'look'): self.assertRegex(drawn, rf"(?m)^  '?{arg}'?: ")

class Text(unittest.TestCase):
    def test_a_word_and_the_way_for_a_dark_camera(self):
        import contextlib, io; from unittest import mock; from xt2helper import terminal
        t = terminal.Terminal(1); t.hold = t.dark = True
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with mock.patch('builtins.input', side_effect=['1', 'no', '1', 'install']): self.assertEqual(t.ask('auto.word.install', ['yes', 'no']), 'yes')
            with mock.patch('builtins.input', side_effect=['m', 't', 'd']), self.assertRaises(Go) as go: t.ask('auto.light.install', ['green', 'orange'])
        self.assertEqual(go.exception.to, 'dark'); self.assertNotIn('  m  ', out.getvalue())

    def test_stopped_while_the_camera_may_write(self):
        """In a terminal, too, the light is what the last words are about, after an error and after Ctrl+C."""
        import contextlib, io; from unittest import mock; import helper
        for stop in KeyboardInterrupt, ValueError('x'):
            def run(g): g.ui.hold = True; raise stop
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()), mock.patch.object(helper.guide.Guide, '__init__', lambda g, ui, *a: setattr(g, 'ui', ui)), mock.patch.object(helper.guide.Guide, 'run', run), mock.patch.object(helper.lock, 'take', lambda: None), mock.patch.object(helper.drives, 'system', lambda: None), mock.patch('builtins.input', side_effect=['2']): helper.in_terminal()
            self.assertIn("don't switch off", out.getvalue())

class Once(unittest.TestCase):
    def test_the_second_one_gives_the_address_of_the_first(self):
        with tempfile.TemporaryDirectory() as d:
            one, two = alone.Alone(d), alone.Alone(d); self.assertIsNone(one.take()); self.assertEqual(two.take(), ''); one.say('http://127.0.0.1:1234/x/'); self.assertEqual(two.take(), 'http://127.0.0.1:1234/x/')
    def test_without_builds_it_says_what_to_do(self):
        """Straight from the repository there are no recipes."""
        with tempfile.TemporaryDirectory() as d:
            import shutil; shutil.copy(os.path.join(HERE, 'helper.py'), d); shutil.copytree(os.path.join(HERE, 'xt2helper'), os.path.join(d, 'xt2helper'))
            p = subprocess.run([sys.executable, '-I', os.path.join(d, 'helper.py'), '--address'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30); self.assertEqual(p.returncode, 1); self.assertIn(b'releases', p.stdout); self.assertEqual(p.stdout.count(b'xt2-helper.zip'), 2); self.assertNotIn(b'Traceback', p.stdout)

if __name__ == '__main__': unittest.main()
