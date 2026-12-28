"""The guide as text, for a computer without a browser."""
import time
from . import screens
from .guide import Go

class Terminal:
    least, track, hold, dark = 0, False, False, False
    def __init__(self, language=1): self.language, self.told = language, 0
    def show(self, key, answers, kw):
        s = screens.fill(key, self.language, kw, answers); self.told = 0
        print('\n' + '=' * 60 + '\n' + s['head'].upper() + '\n')
        for line in s['lines']: print(('  !! ' if line['warn'] else '  - ') + line['t'])
        if key in ('card.in', 'nevers'): print('\n'.join('  ' + f[self.language] for f in (screens.autoscreens.FOOT[:1] + screens.FOOT[1:] if self.track else screens.FOOT)))
        if s['more']: print('\n' + '\n'.join('  ' + t for t in s['more'].split('\n')))
        if s['link']: print('\n  ' + s['link']['to'])
        return s
    def ask(self, key, answers, **kw):
        s = self.show(key, answers, kw); print()
        for n, o in enumerate(s['options'], 1): print(f'  {n}  {o["t"]}')
        w = lambda k: screens.WORDS[k][self.language]
        ways = dict({} if self.hold else {'m': 'menu', 't': 'trouble'}, **{'d': 'dark'} if self.dark else {}); print('   '.join(f'  {k}  {w(to)}' for k, to in ways.items()))
        while True:
            typed = input('> ').strip().lower()
            if typed in ways: raise Go(ways[typed])
            if typed.isdecimal() and 1 <= int(typed) <= len(answers): 
                a = answers[int(typed) - 1]; a = a[0] if isinstance(a, tuple) else a; word = s['word'].get(a)
                if not word or screens.typed(key, a, input(w('type').replace('{word}', word) + ': ')): return a
    def wait(self, key, **kw):
        self.show(key, (), kw)
        print('  ...', flush=True)
    def progress(self, part):
        if int(part * 10) > self.told: self.told = int(part * 10); print(f'  {self.told * 10} %', flush=True)
    def sleep(self, seconds): time.sleep(seconds)
