#!/usr/bin/env python3
"""The measuring build writes its pages to the card (card_log.c) in the whole emulated camera, started from the card, with the camera's own file system.

  measure/card_images.sh                                            two cards of 4 GB with 64 MB of FAT32 in work/cards: fat.img with a picture and an XT2LOG.TXT on it, full.img without room
  emulator/python.sh measure/try_card_log.py new|fat|full|none|out [measure-locked]      new: the emulator's empty 8 GB card; out: it is taken out after the start

Two half presses with the list after each, once more without a press; then with fat and new a picture, the list opened while many pictures are being saved, a picture. Says `good` or what is wrong.
"""
import json, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
what, NAME = (sys.argv[1:] + ['measure-locked'])[:2]
os.environ['ALL_BUILT'] = os.path.join(ROOT, 'work', 'all-' + NAME)
sys.argv = [sys.argv[0], 'nothing']                     # try_all.py runs what it is told
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu', 'emulator', 'measure')]
import camera, typed
if what in ('fat', 'full'):
    camera.CAMERA['sd_card'] = {'image': f'work/cards/{what}.img'}
import try_all, files
with open(os.path.join(ROOT, 'ultratrack', 'sim', 'follow_arm.py')) as o:
    code = o.read()
NAMES = eval(code[code.index('\nMEASURE = ') + 11:].split(')', 1)[0] + ')')
sym = files.symbols('follower')
TEXT, OPEN, SAVE, REPORT, SLEEP = sym['m'] + 4 * len(NAMES), 0x9651dc, 0x9505dc, 0xcee790, 0xceed9c

class Card(try_all.FromCard):
    def run(s, ms):
        run = s.c.run
        name = lambda at: s.c.read(at, 48).split(b'\0')[0].decode('latin1')
        note = lambda f: lambda core: s.events.append((round(s.c.ms, 1), *f(core)))
        more = {OPEN: note(lambda c: ('open', name(s.c.reg(c, 'r1')), s.c.reg(c, 'r2'))), SAVE: note(lambda c: ('picture', name(s.c.reg(c, 'r0')))), REPORT: note(lambda c: ('firmware reports', hex(s.c.reg(c, 'r0')))),
                **{sym[k] & ~1: note(lambda c, k=k: (k, hex(s.c.reg(c, 'r0')), hex(s.c.reg(c, 'r1')))) for k in ('opened', 'written', 'closed', 'dropped', 'to_card') if k in sym}}
        s.c.run = lambda ms, stops: run(ms, stops | more | s.extra)
        try:
            super().run(ms)
        finally:
            s.c.run = run
    events, extra = [], {}
    def shown(s):
        return [s.c.read(TEXT + 58 * k, 58).decode('utf-16-le').split('\0')[0] for k in range(4)]
    def page(s, title):
        rows = s.shown()
        print(f'{s.c.ms:8.0f} {title}: {rows}, failure {s.c.b.failure()[:200]}', *s.events, sep='\n         ', flush=True); s.events.clear()
        return rows
    def expect(s, good, why):
        s.failed += not good
        if not good: print('BAD ', why, flush=True)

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
before = tree(b) if what not in ('none', 'out') else {}
print('on the card', {k: len(v) for k, v in before.items()})
t.turn('C'); t.keys('menu left down right down right')
rows = t.page('before a press')
t.expect('FILE' not in rows[0] and not any('XT2LOG' in str(e) for e in t.events), 'something was written before a press')
while t.list()[1] != 9:
    t.keys('down')
t.keys('menu menu menu')
files_wanted = what in ('new', 'fat')
word = (lambda n: f'FILE {n}') if files_wanted else (lambda n: 'NO FILE')
def press(ms):
    before = t.c.word(sym['shared']); t.half_press(ms)
    if t.c.word(sym['shared']) == before:              # without a card, or with a full one, there is no follower, and so nothing to write: as if there had been a press
        print('no press for the follower'); t.c.write(sym['shared'], struct.pack('<I', 2 * int(t.c.ms) + 1)); t.c.write(sym['m'] + 4 * len(NAMES) + 4 * 58, bytes(4))
press(1500); t.keys('menu right'); rows = t.page('first')
t.expect(rows[0].endswith(' ' + word(1)), rows[0]); t.c.screenshot(f'log-{what}-first')
t.keys('left right'); second = t.page('left, right: no press since')
t.expect(second[0].startswith('BEFORE'), second)
if files_wanted:
    n = tree(b).get('/XT2LOG.TXT', b'').count(b'PAGE 1\r\n'); t.expect(n == 1, f'{n} texts')
t.keys('menu menu menu'); press(700 if files_wanted else 1500); t.keys('menu right'); rows = t.page('after another press')
t.expect(rows[0].endswith(' ' + word(2)), rows[0])
t.keys('menu menu menu')

def picture(title):                                     # at S: at C the emulated camera stands still after a picture, with the original firmware too
    t.turn('S')
    t.c.pin(camera.S1, False); t.run(1200); t.c.pin(camera.S2, False); t.run(300); t.c.pin(camera.S2, True); t.c.pin(camera.S1, True); t.run(4000); t.turn('C'); t.page(title)

if files_wanted:                                        # the emulator has no bursts: the menu's task is made to ask for more pictures, by the function that a real one was saved with
    real = []
    stop = lambda core: real.append((*(t.c.reg(core, f'r{k}') for k in (1, 2, 3)), t.c.read(t.c.reg(core, 'sp'), 8)))
    t.extra = {SAVE: stop}; picture('a picture'); t.extra = {}
    number = max(int(k[-8:-4]) for k in tree(b) if k.endswith('.JPG'))
    _, size, zero, more = real[0]                       # its own memory is gone by now: as many bytes of the firmware instead
    data = 0xb60000; made, content = [], t.c.read(data, size)
    def pictures_at(place, n):
        """The next time the menu's task comes to `place`, `n` pictures are to be saved first."""
        left, back = [n], []
        def go(core):
            r = lambda k, v: t.c.b.reg_write(core, json.dumps({'Arm32': {'R': k}}), v)
            if not back:
                if t.c.reg(core, 'lr') >> 16 not in (2, 3): return             # another task sleeps
                back.append([t.c.reg(core, f'r{k}') for k in range(4)] + [t.c.reg(core, 'sp'), t.c.reg(core, 'lr'), core, t.c.b.reg_read(core, '"Pstate"')])
            sp, lr = back[0][4:6]
            if t.c.reg(core, 'sp') not in (sp, sp - 32) or left[0] < 0: return
            if left[0]:
                left[0] -= 1; name = f'A:\\DCIM\\100_FUJI\\DSCF{number + 1 + len(made):04}.JPG'; made.append(name[2:].replace('\\', '/'))
                t.c.write(0x17f000, name.encode() + bytes(8)); t.c.write(sp - 32, more + struct.pack('<2I', 0x17f040, 0)); t.c.write(0x17f040, struct.pack('<I', 0xe12fff1e))        # bx lr in place of what is told that it is saved
                for k, v in zip((0, 1, 2, 3, 13, 14), (0x17f000, data, size, zero, sp - 32, place)): r(k, v)
                s_ = back[0][7]; t.c.b.reg_write(core, '"Pstate"', s_ & ~0x20); t.c.b.reg_write(core, '"Pc"', SAVE)
            else:
                left[0] = -1
                for k, v in zip((0, 1, 2, 3, 13, 14), back[0]): r(k, v)
        t.extra = {place & ~1: go}
    def busy(title, place, n):
        t.half_press(700); pictures_at(place, n); start = t.c.ms; t.keys('menu right'); t.extra = {}
        rows = t.page(title); return rows[0]
    texts = lambda: tree(b)['/XT2LOG.TXT'].count(b'PAGE 1\r\n')
    t.expect(busy('list opened while 3 pictures are being saved', sym['to_card'], 3).endswith(' FILE 3'), 'not written after them'); t.keys('menu menu menu')
    t.expect(busy('the same with 25', sym['to_card'], 25).endswith(' NO FILE'), 'written?'); t.run(3000); t.expect(texts() == 3, f'{texts()} texts')
    t.keys('left right'); rows = t.page('left, right'); t.expect(texts() == 4 and rows[0].endswith(' FILE 4'), f'{texts()} texts'); t.keys('menu menu menu')
    t.expect(busy('3 pictures come right after the file was asked for', SLEEP, 3).endswith(' FILE 5'), 'not written'); t.keys('menu menu menu'); t.run(1000)
    now = tree(b); t.expect(len(made) == 31 and all(now.get(k) == content for k in made), f'{len(made)} pictures from the menu\'s task are not as they should be')
    picture('a last picture')
after = tree(b) if what not in ('none', 'out') else {}
print('on the card', {k: (len(v), v[:2].hex(), v[-2:].hex()) for k, v in after.items()})
for k, v in before.items():
    t.expect(k in after and (after[k].startswith(v) if k == '/XT2LOG.TXT' else after[k] == v), f'{k} has changed')
if files_wanted:
    text = after['/XT2LOG.TXT'][len(before.get('/XT2LOG.TXT', b'')):].decode('ascii')
    with open(os.path.join(camera.OUT, f'log-{what}.txt'), 'w') as o: o.write(text)
    all_texts = typed.read_file(text); print(typed.show_file(text)[-1500:])
    t.expect([h['log'] for h, _, _ in all_texts] == list(range(1, len(all_texts) + 1)) and all(list(p) == list('123456') and all(len(v) == 4 for v in p.values()) for _, p, _ in all_texts), 'the texts')
    pictures = sorted(k for k in after if k.endswith('.JPG') and k not in before)
    first = 1 + max([int(k[-8:-4]) for k in before if k.endswith('.JPG')] or [0])
    t.expect(len(pictures) == 33 and pictures == [f'/DCIM/100_FUJI/DSCF{first + k:04}.JPG' for k in range(len(pictures))], pictures)
    t.expect(all(after[k][:2] == b'\xff\xd8' and after[k][-2:] == b'\xff\xd9' for k in (pictures[0], pictures[-1])), 'a picture is not whole')
else:
    t.expect('/XT2LOG.TXT' not in after or what == 'full' and not after['/XT2LOG.TXT'], 'a file')
overlay, commands = t.start.flash()
t.expect(not any(overlay) and not commands and b.failure() == 'null', 'flash or failure')
print(what, 'good' if not t.failed else 'BAD', 'not as patched', t.failed)
