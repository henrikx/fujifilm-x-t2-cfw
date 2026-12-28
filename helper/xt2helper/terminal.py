"""The guide as text, for a computer without a browser."""
import time
from . import screens
from .guide import Go

class Terminal:
    def __init__(self, language=1): self.language, self.told = language, 0
    def show(self, key, answers, kw):
        s = screens.fill(key, self.language, kw, answers); self.told = 0
        print('\n' + '=' * 60 + '\n' + s['head'].upper() + '\n')
        for line in s['lines']: print(('  !! ' if line['warn'] else '  - ') + line['t'])
        if key in ('card.in', 'nevers'): print('\n'.join('  ' + f[self.language] for f in screens.FOOT))
        if s['more']: print('\n' + '\n'.join('  ' + t for t in s['more'].split('\n')))
        if s['link']: print('\n  ' + s['link']['to'])
        return s
    def ask(self, key, answers, **kw):
        s = self.show(key, answers, kw); print()
        for n, o in enumerate(s['options'], 1): print(f'  {n}  {o["t"]}')
        w = lambda k: screens.WORDS[k][self.language]
        print(f'  m  {w("menu")}   t  {w("trouble")}')
        while True:
            typed = input('> ').strip().lower()
            if typed in ('m', 't'): raise Go('menu' if typed == 'm' else 'trouble')
            if typed.isdecimal() and 1 <= int(typed) <= len(answers): a = answers[int(typed) - 1]; return a[0] if isinstance(a, tuple) else a
    def wait(self, key, **kw):
        self.show(key, (), kw)
        print('  ...', flush=True)
    def progress(self, part):
        if int(part * 10) > self.told: self.told = int(part * 10); print(f'  {self.told * 10} %', flush=True)
    def sleep(self, seconds): time.sleep(seconds)
