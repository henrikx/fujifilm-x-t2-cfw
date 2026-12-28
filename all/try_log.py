#!/usr/bin/env python3
"""The build with mods/log/ in the whole emulated camera, started from the card (docs/card-log.md): off, ticked in the menu by hand, with photos and without.

  measure/card_images.sh                                              two cards of 4 GB in work/cards: fat.img with a picture on it, full.img without room
  ALL_BUILT=work/all-locked-highlight-zebra-log-long emulator/python.sh all/try_log.py new|fat|full|none|out|many       out: the card is taken out after the start; many: 30 photos

Says `good` or what is wrong. The emulated unit counts nothing, so the shares are 0 here. The file: work/emu-out/log-CASE.txt"""
import json, os, re, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
what = sys.argv[1]; sys.argv = [sys.argv[0], 'nothing']         # try_all.py runs what it is told
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu', 'card', 'emulator')]
import camera
if what in ('fat', 'full'):
    camera.CAMERA['sd_card'] = {'image': f'work/cards/{what}.img'}
import try_all, files
sym = files.symbols('mod-log')
OPEN, SAVE, REPORT, SWITCH, SWITCH_KEPT, SWITCH_FLASH = 0x9651dc, 0x9505dc, 0xcee790, 0x1192a0d, 0x1194131, 0x122064c + 0x191
FILE = '/XT2STATE.TXT'

class Card(try_all.FromCard):
    events, calls, boxes = [], [], 0
    def run(s, ms):
        run = s.c.run
        name = lambda at: s.c.read(at, 48).split(b'\0')[0].decode('latin1')
        note = lambda f: lambda core: s.events.append((round(s.c.ms, 1), *f(core)))
        def call(k):
            def go(core):
                s.calls.append((k, core, s.c.reg(core, 'sp')))
                if k != 'run': s.events.append((round(s.c.ms, 1), k, core, hex(s.c.reg(core, 'sp')), hex(s.c.reg(core, 'r0'))))
            return go
        more = {OPEN: note(lambda c: ('open', name(s.c.reg(c, 'r1')), s.c.reg(c, 'r2'))), SAVE: note(lambda c: ('picture', name(s.c.reg(c, 'r0')))), REPORT: note(lambda c: ('firmware reports', hex(s.c.reg(c, 'r0')))),
                **{sym[k]: call(k) for k in ('run', 'opened', 'written', 'closed', 'dropped', 'stop')}}
        s.c.run = lambda ms, stops: run(ms, stops | more)
        try:
            super().run(ms)
        except Exception:
            print(f'{s.c.ms:8.0f} the emulator ends here', *s.events, sep='\n         '); raise
        finally:
            s.c.run = run
    def page(s, title):
        print(f'{s.c.ms:8.0f} {title}: switch {s.switch()}, failure {s.c.b.failure()[:200]}', *s.events, sep='\n         ', flush=True); s.last = list(s.events); s.events.clear()
    def switch(s): return tuple(s.c.word(a, 'B') for a in (SWITCH, SWITCH_KEPT, SWITCH_FLASH))
    def expect(s, good, why):
        s.failed += not good
        if not good: print('BAD ', why, flush=True)
    def count(s, k): return sum(x[1] == k for x in s.last)
    def memory(s): return s.c.read(sym['STATE'], sym['STATE_END'] - sym['STATE'])
    def text(s): return s.c.read(sym['row'], 80).decode('utf-16-le').split('\0')[0]
    def box(s, title):
        """SET UP, SCREEN SET-UP, DISPLAY CUSTOM SETTING, its last row, MENU/OK, and out again."""
        s.keys('menu left down down down down down right ' + ('' if s.boxes else 'down down ') + 'right' + ' down' * 13 + ' right' + ' down' * 28); s.c.screenshot(f'log-{what}-{title}-before'); s.words = s.text(); s.keys('menu'); s.c.screenshot(f'log-{what}-{title}-after'); s.keys('back back back'); s.boxes += 1; s.leave(); s.run(8000); s.page(title)                # from so deep live view takes some seconds here; the menu remembers the page of SET UP
    def leave(s): s.c.half_press(); s.run(400); s.c.half_press(False); s.run(3000)
    def photo(s, title, after=4000):                            # at S: at C the emulated camera stands still after a picture, with the original firmware too
        s.c.pin(camera.S1, False); s.run(1200); s.c.pin(camera.S2, False); s.run(300); s.c.pin(camera.S2, True); s.c.pin(camera.S1, True); s.run(after); s.page(title)

def tree(b):
    out = {}
    def walk(entries):
        for e in entries:
            if e['kind'] == 'file': out[e['path']] = bytes(b.card_read('sd', e['path']))
            walk(e['children'])
    walk(json.loads(b.card_tree('sd', None))['entries'])
    return out

if what == 'none':
    begin = try_all.try_card.Start.run
    def without(s, ms):
        try_all.try_card.Start.run = begin
        s.c.b.card_contacts('sd', False, False); s.run(ms)
    try_all.try_card.Start.run = without
t = Card(); b = t.c.b
if what == 'out':
    b.card_contacts('sd', False, False); t.run(3000)
readable = what not in ('none', 'out'); wanted = what in ('new', 'fat', 'many')
before = tree(b) if readable else {}; print('on the card', {k: len(v) for k, v in before.items()})
blocks = lambda: [x for x in re.split(rb'(?=XT2 STATE )', tree(b).get(FILE, b'')) if x]

t.page('started'); t.expect(t.switch() == (1, 1, 1), 'not off at the start')
if wanted:                                                      # off: nothing runs, nothing is written, not a byte of its memory
    t.photo('off, a photo'); t.keys('menu'); t.page('off, the menu'); t.leave(); t.page('off')
    t.expect(not t.calls and not any(t.memory()) and FILE not in tree(b), f'off, and {t.calls}')
t.box('ticked'); t.expect(t.switch() == (0, 0, 1) or t.switch() == (0, 0, 0), 'not on'); print('row', t.words)
t.keys('menu'); t.run(3000); t.page('on, the menu for a record'); t.leave(); t.run(4000); t.page('after')
if readable: print([len(x) for x in blocks()]); print(b''.join(blocks()).decode('latin1')[-6000:])
if wanted:
    n = len(blocks()); t.photo('on, a photo'); t.expect(len(blocks()) == n + 1, f'{len(blocks())} blocks')
if what == 'many':
    n = len(blocks())
    for k in range(30): t.photo(f'photo {k}', 1500)
    t.run(5000); t.page('after them'); names = [x[1].split(b' ')[1:3] for x in ((k, x) for b_ in blocks()[n:] for k, x in enumerate(re.findall(rb'PHOTO [^\r]*', b_)))]
    t.expect([int(x[1]) for x in names] == list(range(3, 33)), names)
if wanted:
    text = tree(b)[FILE]
    with open(os.path.join(camera.OUT, f'log-{what}.txt'), 'wb') as o: o.write(text)
    print(blocks()[-1].decode('latin1')); print('blocks of', [len(x) for x in blocks()], 'bytes')
    t.expect(all(re.search(rb'\r\nEND \d+\r\n$', x) for x in blocks()), 'a block without its end'); t.expect(not any(x > 126 or x < 32 and x not in (10, 13) for x in text), 'not plain text')
t.box('unticked'); t.expect(t.switch()[:2] == (1, 1), 'not off'); print('row', t.words); t.expect(re.fullmatch(r'SAVE LOG TO CARD, [1-9]\d* SAVED' if wanted else 'SAVE LOG TO CARD, NOT SAVED', t.words), 'the row'); n = len(t.calls)
size = len(tree(b).get(FILE, b'')) if readable else 0
if wanted: t.photo('off again, a photo')
t.keys('menu'); t.leave(); t.page('off again'); t.expect(len(t.calls) == n, t.calls[n:])
after = tree(b) if readable else {}
print('on the card', {k: len(v) for k, v in after.items()})
t.expect(len(after.get(FILE, b'')) == size and (wanted or not size), 'written while off, or without room')
for k, v in before.items(): t.expect(after.get(k) == v, f'{k} has changed')
print('calls: core and lowest stack', {k: (c, hex(min(x[2] for x in t.calls if x[:2] == (k, c)))) for k, c in {x[:2] for x in t.calls}})
overlay, commands = t.start.flash()
t.expect(not any(overlay) and not commands and b.failure() == 'null' and t.factory == t.adjustments(), 'flash, failure or adjustments')
print(what, 'good' if not t.failed else 'BAD', 'not as patched', t.failed); sys.exit(bool(t.failed))
