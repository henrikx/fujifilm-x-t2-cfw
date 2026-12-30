#!/usr/bin/env python3
"""The warning at start (docs/start-warning.md) in the whole camera. In the emulator's container, after LONG_FILE=1 MODS="iso highlight zebra log startwarn" all/build.sh:

  ALL_BUILT=work/all-highlight-zebra-log-warn-long emulator/python.sh emulator/startwarn.py CASE... [WITHOUT=FOLDER]
  AUTO      all on auto: nothing is drawn, and the screen is that of the build in WITHOUT=FOLDER, the same mods without this one
  START     power-on with much of it by hand: the texts, their places and colours, gone after ten seconds with nothing left; then playback and back: no warning
  EACH      one setting after the other by its own control; the warning is asked for again by writing its counter, as a start does
  LIMITS    colours at their limits, a zoom that changes while it is shown, settings written into memory
  APERTURE  the aperture ring, OIS, and all at once
  PRESS     gone at once at the shutter button and at AF-ON; a button held since the start doesn't count
  FINDER    in the viewfinder; TURNED: the camera upright; FILM: the drive dial at film; PLAYBACK: switched on with the playback button
  MENU      the row in DISPLAY CUSTOM SETTING, unticked, and a start with it unticked
  WHITE     each white balance chosen in the menu
Ends with 1 if something is wrong. Pictures: EMU_OUT/startwarn-*.png"""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASES = [a for a in sys.argv[1:] if '=' not in a]; WITHOUT = dict(a.split('=') for a in sys.argv[1:] if '=' in a).get('WITHOUT'); sys.argv = sys.argv[:1]
BUILT = os.path.join(ROOT, os.environ['ALL_BUILT'])
sys.path[:0] = [os.path.join(ROOT, d) for d in ('card', 'emulator')]
import try_card
SYM = {n: int(a, 16) for a, _, n in map(str.split, open(os.path.join(BUILT, 'mod-startwarn.sym')))}
IMAGE = open(os.path.join(BUILT, 'ffboot.bin'), 'rb').read()
ELEMENT, ASK, MODE, SCREEN, RECORD = 0x24b9ffc, 0x24bbf4c, 0x1218a70, 0x22e75ec, 0x119f25c
DRIVE, ISO, SHUTTER, EV = 1, 5, 6, 7                                    # inputs of the dials
AF_L, PLAY = (6, 4), (7, 6)
WHITE, YELLOW, RED = 'ffffff', 'ffdc00', 'ff3020'
COLOURS = {'w': WHITE, 'y': YELLOW, 'r': RED}
bad = 0

def check(what, good, more=''):
    global bad
    bad += not good
    print(f'  {"ok   " if good else "WRONG"} {what} {more if not good else ""}')

class Camera:
    def __init__(s, image=IMAGE, focus='S', pins=(), **dials):
        s.start = try_card.Start(image); s.c = c = s.start.c
        s.dial(**{'drive': 600, 'iso': 1010, 'shutter': 1010, 'ev': 555} | dials); s.focus(focus)
        for pin, high in pins: c.pin(pin, high)
        s.force = {}; s.texts, s.asked, s.draws, s.modes = [], [], [], []             # texts: (ms, number of the drawing, name or value, x, y, colour)
        s.start.stops |= {ELEMENT: s.element, ASK: s.ask, SYM['on_drawn']: s.drawn, 0xc10f30: s.mode}
    def dial(s, **to):
        for name, v in to.items(): s.c.b.xpp_adc_input('adc', dict(drive=DRIVE, iso=ISO, shutter=SHUTTER, ev=EV)[name], v)
    def focus(s, to):
        for pin, high in zip((9, 10), try_card.FOCUS[to]): s.c.pin((10, pin), bool(high))
    def ours(s, core): return SYM['CODE'] <= s.c.reg(core, 'lr') < SYM['CODE_END']
    def element(s, core):
        if s.ours(core):
            d = s.c.read(s.c.reg(core, 'r0'), 84)
            s.texts.append((s.c.ms, len(s.draws), s.c.read(struct.unpack_from('<I', d, 8)[0], 12).split(b'\0')[0].decode(), *struct.unpack_from('<hh', d, 16), d[0x3f:0x3c:-1].hex()))
    def ask(s, core):
        if s.ours(core): s.asked.append(s.c.ms)
    def drawn(s, core):
        for at, data in s.force.items(): s.c.write(at, data)            # the firmware writes its own again and again
        s.draws.append((s.c.ms, s.c.word(SCREEN, 'H')))
    def mode(s, core): s.modes.append((round(s.c.ms), s.c.read(MODE, 4).hex()))
    def run(s, ms): s.start.run(ms)
    def keys(s, names):
        for w in names.split():
            name, _, wait = w.partition('/'); name, _, times = name.partition('*')
            for _ in range(int(times or 1)):
                s.c.key(name); s.run(150); s.c.key(name, False); s.run(int(wait or 600))
    def again(s):
        """As if the camera had just been switched on, seen from the drawing."""
        s.texts.clear(); s.asked.clear(); s.draws.clear(); n = s.c.word(SYM['starts']); s.c.write(SYM['starts'], struct.pack('<I', n + 1 + n % 2))
    def last(s, k=-1):
        """The texts of the last drawing that had some: 'ISO 400y|SS 1/60r'"""
        n = sorted({t[1] for t in s.texts})[k] if s.texts else None
        line = [t for t in s.texts if t[1] == n]
        out = []
        for t in line:
            if t[5] == WHITE: out.append(t[2])
            else: out[-1] += ' ' + t[2] + {YELLOW: 'y', RED: 'r'}.get(t[5], '?')
        return '|'.join(out)
    def view(s): _, _, w, h, rgba = s.c.b.display_frames()[0]; return w, h, bytes(rgba)
    def picture(s, name): s.c.screenshot('startwarn-' + name)
    def shown(s, what, text, ms=900, name=None):
        s.again(); s.run(ms); check(f'{what}: {text or "nothing"}', s.last() == text, s.last() or 'nothing')
        if name: s.picture(name)
        s.run(max(0, 11000 - ms)); s.gone(what)
    def gone(s, what, most=10150):
        """Not drawn again after ten seconds from the first one."""
        if s.texts: check(f'{what}: gone after ten seconds', s.texts[-1][0] - s.texts[0][0] < 10000 and s.draws[-1][0] > s.texts[-1][0] and next(d[0] for d in s.draws if d[0] > s.texts[-1][0] + 5) - s.texts[0][0] < most,
                          (s.texts[0][0], s.texts[-1][0], [round(d[0]) for d in s.draws[-6:]]))
    def end(s, name): check(f'{name}: the emulator is content', s.c.b.failure() == 'null', s.c.b.failure())

def differ(a, b):
    """Points that differ, but for the clock and the counter at the top."""
    (w, h, p), (_, _, q) = a, b; at = [divmod(i // 4, w) for i in range(0, len(p), 4) if p[i:i + 3] != q[i:i + 3]] if len(p) == len(q) else []
    if at: print('    differ from', min(at), 'to', max(at), 'columns', min(x for _, x in at), max(x for _, x in at))
    return sum(p[i:i + 3] != q[i:i + 3] for i in range(0, len(p), 4)) if p != q else 0

def auto():
    a, b = Camera(), None
    a.run(12500); check('all on auto: nothing is drawn', not a.texts and len(a.draws) > 2, a.texts[:4]); a.picture('auto')
    other = WITHOUT
    if other:
        b = try_card.Start(open(os.path.join(ROOT, other, 'ffboot.bin'), 'rb').read())
        for ch, v in (DRIVE, 600), (ISO, 1010), (SHUTTER, 1010), (EV, 555): b.c.b.xpp_adc_input('adc', ch, v)
        for pin, high in zip((9, 10), try_card.FOCUS['S']): b.c.pin((10, pin), bool(high))
        b.run(12500); _, _, w, h, rgba = b.c.b.display_frames()[0]
        check('the screen is the same as without the mod', differ(a.view(), (w, h, bytes(rgba))) == 0, differ(a.view(), (w, h, bytes(rgba))))
    a.end('AUTO')

MUCH = 'ISO 400y|DRIVE CLy|SS 1/30r|EV +1.7r|FOCUS Mr'
def start():
    a = Camera(focus='M', iso=230, shutter=500, ev=300, drive=500)
    a.run(12200); check(f'power-on: {MUCH}', a.last() == MUCH and a.last(0) == MUCH, (a.last(0), a.last())); a.picture('start')
    a.run(11000); a.gone('power-on'); after = a.view(); a.picture('start-gone')
    print('    screens before the first text', [(round(m), hex(n)) for m, n in a.draws if m < a.texts[0][0]])
    print(f'    from {a.texts[0][0]:.0f} to {a.texts[-1][0]:.0f} ms, {len({t[1] for t in a.texts})} drawings of ours, {len(a.asked)} asked for; changes of state {a.modes}')
    a.texts.clear(); a.run(3000); check('and nothing is left: later drawings are the same', differ(after, a.view()) == 0, differ(after, a.view()))
    a.keys('play/3000'); a.keys('play/4000'); a.c.half_press(); a.run(200); a.c.half_press(False); a.run(3000)
    check('playback and back: no warning', not a.texts and a.c.read(MODE, 1) == b'\3' and len(a.modes) >= 3, (a.texts[:3], a.modes)); a.end('START')

def each():
    a = Camera(); a.run(16000); check('all on auto at power-on', not a.texts)
    a.shown('nothing by hand', '')
    for what, dials, text in (('ISO 200', dict(iso=91), 'ISO 200y'), ('ISO 1600', dict(iso=505), 'ISO 1600y'), ('ISO 3200', dict(iso=643), 'ISO 3200r'), ('shutter 1/250', dict(shutter=656), 'SS 1/250y'),
                              ('shutter 1/30', dict(shutter=500), 'SS 1/30r'), ('shutter 1/4', dict(shutter=300), 'SS 1/4r'), ('EV -1', dict(ev=711), 'EV -1y'), ('EV +1.7', dict(ev=300), 'EV +1.7r'),
                              ('drive CH', dict(drive=390), 'DRIVE CHy'), ('drive BKT', dict(drive=280), 'DRIVE AE BKTy')):
        a.dial(**dials); a.run(1500); a.shown(what, text, name=text.replace(' ', '-').replace('/', '-')[:-1] if what in ('ISO 1600', 'drive BKT') else None)
        a.dial(**{'iso': 1010, 'shutter': 1010, 'ev': 555, 'drive': 600} | {}); a.run(800)
    a.focus('M'); a.run(1500); a.shown('focus switch at M', 'FOCUS Mr', name='focus'); a.focus('S'); a.run(1000)
    a.focus('C'); a.run(1500); a.shown('focus switch at C', ''); a.focus('S'); a.run(1000)
    a.end('EACH')

def poke(a, **what):
    at = dict(iso=0x119f2ca, balance=0x119f2b2, kelvin=0x119f2b3, ois=0x119f7c4, there=0x1218e1f, ev=0x119f2ce, kind=0x119f260, mode=RECORD)
    for name, v in what.items(): a.c.write(at[name], bytes([v & 0xff]))

def limits():
    a = Camera(shutter=656); a.run(16000); a.shown('shutter 1/250', 'SS 1/250y')
    shown, base = a.c.word(0x10c62b4), a.c.word(0x1025344); steps, lengths, step = base + 0x1a0f80, base + 0x1a2134, 0x1183008
    def shutter(v): a.force[shown + 0x300] = struct.pack('<i', v)
    for v, text in (6000, 'SS 1/60y'), (5000, 'SS 1/50r'), (-100, 'SS 1sr'), (-3000, 'SS 30sr'): shutter(v); a.shown(f'shutter {v}', text)
    print('    of the lens:', a.c.read(steps, 1).hex(), a.c.read(lengths, 8).hex(), a.c.read(step, 2).hex())
    a.force |= {steps: b'\1', lengths: struct.pack('<H', 350)}
    for v, text in (6000, 'SS 1/60y'), (5000, 'SS 1/50r'): shutter(v); a.shown(f'35 mm, shutter {v}', text)
    a.force[lengths] = struct.pack('<H', 2000)
    for v, text in (20000, 'SS 1/200y'), (16000, 'SS 1/160r'): shutter(v); a.shown(f'200 mm, shutter {v}', text)
    a.force[0x122eaf7] = b'\0'; a.shown('200 mm, but the lens is not known', 'SS 1/160y'); a.force[0x122eaf7] = b'\1'
    a.force[lengths] = b'\xff\xff'; a.shown('no focal length', 'SS 1/160y')
    a.force |= {steps: b'\4', lengths: struct.pack('<4H', 550, 900, 1500, 2000), step: b'\0\0'}
    a.again(); a.run(700); first = a.last(); a.force[step] = b'\2\0'; a.run(700); check('a zoom that is turned in the middle of it', (first, a.last()) == ('SS 1/160y', 'SS 1/160y'), (first, a.last()))
    a.force[step] = b'\3\0'; a.run(400); check('and turned on to 200 mm: red', a.last() == 'SS 1/160r', a.last()); a.end('LIMITS')

def aperture():
    """An aperture ring that is not on A, on a lens that says so."""
    a = Camera(); a.run(14000); a.c.write(0x1218e1e, b'\2'); a.dial(shutter=656); a.run(1500); a.shown('ring and shutter', 'SS 1/250y|F 1.0y'); a.dial(shutter=1010); a.run(1500); a.shown('ring', 'F 1.0y')
    shown = a.c.word(0x10c62b4); a.force[shown + 0x316] = struct.pack('<H', 560); a.shown('5.6', 'F 5.6y', name='aperture')
    a.force[0x1218e0f] = b'\0'; a.shown('the same without a lens', ''); a.force[0x1218e0f] = b'\1'
    a.dial(shutter=656, ev=300); a.run(1500); a.shown('EV with ring and shutter', 'SS 1/250y|EV +1.7r|F 5.6y'); a.dial(iso=643); a.run(1500); a.shown('and ISO: no EV', 'ISO 3200r|SS 1/250y|F 5.6y')
    a.focus('M'); a.dial(drive=390, iso=230, shutter=500); a.run(1500); a.force |= {0x1218e1f: b'\1', 0x119f7c4: b'\0', 0x119f2b2: b'\x0b', 0x119f2b3: b'\x16'}; a.run(1500)
    a.shown('all at once', 'ISO 400y|DRIVE CHy|SS 1/30r|F 5.6y|FOCUS Mr|OIS OFFr|WB 5600Ky', name='all'); a.force[0x119f7c4] = b'\1'
    a.shown('OIS on', 'ISO 400y|DRIVE CHy|SS 1/30r|F 5.6y|FOCUS Mr|WB 5600Ky'); a.force |= {0x119f7c4: b'\0', 0x1218e1f: b'\0'}; a.shown('a lens without OIS', 'ISO 400y|DRIVE CHy|SS 1/30r|F 5.6y|FOCUS Mr|WB 5600Ky'); a.end('APERTURE')

def press():
    a = Camera(iso=230); a.run(16000)
    a.again(); a.run(700); there = len(a.texts); a.c.half_press(); at = a.c.ms; a.run(500); a.picture('pressed')
    check('half press: gone at once', there and a.texts[-1][0] < at + 5 and any(d[0] < at + 120 for d in a.draws if d[0] > at), (at, a.texts[-1], a.draws[-3:])); a.c.half_press(False); a.run(1200)
    check('and it stays away', a.texts[-1][0] < at + 5)
    a.again(); a.run(700); a.c.half_press(); at = a.c.ms; a.run(40); a.c.half_press(False); a.run(1200); check('a tap of 40 ms: gone', a.texts and a.texts[-1][0] < at + 60, (at, a.texts[-1:]))
    a.c.half_press(); a.run(600); a.again(); a.run(700); there = len(a.texts); check('held since the start: shown', there); a.c.half_press(False); a.run(300); more = len(a.texts); a.c.half_press(); at = a.c.ms; a.run(500); a.c.half_press(False)
    check('and gone at the next press', more > there and a.texts[-1][0] < at + 5, (at, a.texts[-1:])); a.run(3000)
    a.c.key('back'); a.run(3000); a.c.key('back', False); a.run(500); a.keys('down*7 right down*2 menu/1200'); a.c.half_press(); a.run(400); a.c.half_press(False); a.run(6000)       # AF-L is AF-ON, as in iso.py
    a.again(); a.run(700); there = len(a.texts); a.c.pin(AF_L, False); at = a.c.ms; a.run(500); held = a.c.read(0x121ac55, 1)
    check('AF-ON: gone at once', there and held == b'\2' and a.texts[-1][0] < at + 100, (at, held, a.texts[-1:], a.draws[-4:])); print(f'    after {next((d[0] for d in a.draws if d[0] > max(at, a.texts[-1][0] + 3)), 0) - at:.0f} ms'); a.c.pin(AF_L, True); a.end('PRESS')

def finder():
    a = Camera(focus='M', iso=230, shutter=500, ev=300, drive=500, pins=[((0, 15), False)]); a.run(5000); a.c.pin((0, 15), True); a.run(7000); a.picture('finder-start'); print('    at power-on:', a.view()[:2], a.last())
    a = Camera(focus='M', iso=230, shutter=500, ev=300, drive=500); a.run(16000); a.c.pin((0, 15), False); a.run(200); a.c.pin((0, 15), True); a.run(3000); a.picture('finder-before'); a.run(5000)
    check('the viewfinder is on', a.view()[0] == 1024 or a.c.read(0x119e445, 1) in (b'\1', b'\2'), a.view()[:2]); before = a.view()
    poke(a, balance=11, kelvin=22); a.force |= {0x1218e1f: b'\1', 0x119f7c4: b'\0'}; a.shown('viewfinder', MUCH + '|OIS OFFr|WB 5600Ky', name='finder'); a.force = {0x1218e1f: b'\0'}; poke(a, balance=0); a.run(1500)
    a.picture('finder-gone'); check('and nothing is left', differ(before, a.view()) == 0, differ(before, a.view())); a.end('FINDER')

def turned():
    for name, y in ('left', 0xc0), ('right', 0x40):
        for eye in 0, 1:
            a = Camera(focus='M', iso=230, shutter=500, ev=300, drive=500); a.run(14000)
            for r, v in {1: 0, 2: 0, 3: y, 4: 0, 5: 0xfa, 6: 0x40}.items(): a.c.b.xpp_i2c_part_input('i2c1', 0x1c, r, v)       # gravity along y instead of x, as in square.py
            if eye: a.c.pin((0, 15), False); a.run(200); a.c.pin((0, 15), True)
            a.run(5000); poke(a, balance=11, kelvin=22); a.shown(f'turned {name}{" finder" if eye else ""}', MUCH + '|WB 5600Ky', name=f'turned-{name}{"-finder" if eye else ""}')
            print('    screen number', hex(a.c.word(SCREEN, 'H')))
    a.end('TURNED')

def film():
    for name, at, text in ('multi', 800, 'ISO 400y|DRIVE MULTIy|SS 1/30r'), ('panorama', 1000, 'ISO 400y|DRIVE PANORAMAy|SS 1/30r'):
        a = Camera(drive=at, iso=230, shutter=500); a.run(12200); check(f'{name}: {text}', a.last() == text, a.last()); a.picture(name); a.end(name)
    a = Camera(drive=60, focus='M', iso=230, shutter=500, ev=300); a.run(12200); check('film: MOVIE only', a.last() == 'MOVIE' and a.last(0) == 'MOVIE', (a.last(0), a.last())); a.picture('movie'); a.run(5000); a.gone('film'); a.end('FILM')

def playback():
    """The state that comes after power-on is changed to playback, as with the playback button held; the emulator doesn't start so by itself."""
    a = Camera(iso=230); ask = a.start.stops[0xc10f30]; a.start.stops[0xc10f30] = lambda core: (a.modes or a.c.write(MODE + 3, b'\4'), ask(core))
    a.run(14000); a.picture('playback'); a.c.half_press(); a.run(300); a.c.half_press(False); a.run(9000); print('    ', a.modes, a.c.read(MODE, 4).hex(), hex(a.c.word(SCREEN, 'H')))
    check('started in playback, and left it: nothing', not a.texts and a.modes[0][1] == '01000004', a.texts[:2]); a.end('PLAYBACK')

LIST = 'menu/1700 left/1300 down*4 down/1300 right/1500 down*2 right/1700 down*13 right/1700'      # to DISP. CUSTOM SETTING
def menu():
    a = Camera(iso=230); a.run(16000); a.shown('ticked from the start', 'ISO 400y')
    ours, logs = (lambda: a.c.read(0x1192a0f, 1)[0]), (lambda: a.c.read(0x1192a0d, 1)[0])
    a.again(); a.keys(LIST); a.picture('menu-first'); a.texts.clear(); a.keys('down*27'); a.picture('menu-firmware'); before = a.c.read(0x119287c, 0x400)
    a.keys('down'); was = logs(); a.keys('menu/1000'); check('the row of the log still changes its own setting', logs() == 1 - was and ours() == 0, (was, logs(), ours())); a.keys('menu/1000')
    a.keys('down'); a.picture('menu-ticked'); a.keys('menu/1000'); a.picture('menu-unticked'); check('ours unticked', ours() == 1 and logs() == was, (ours(), logs()))
    after = a.c.read(0x119287c, 0x400); print('    settings changed at', [hex(0x119287c + k) for k in range(0x400) if before[k] != after[k]][:20])
    check('nothing is drawn in the menus', not a.texts, a.texts[:3]); a.c.half_press(); a.run(400); a.c.half_press(False); a.run(4000); a.shown('unticked', '')
    a.end('MENU'); a = Camera(iso=230); a.run(16000); a.keys(LIST + ' down*29 menu/1000'); check('unticked', ours() == 1, ours()); a.keys('menu/1000'); check('ticked again', ours() == 0, ours()); a.c.half_press(); a.run(400); a.c.half_press(False); a.run(8000); print('    kept', a.c.read(0x1194133, 1)); a.shown('ticked again', 'ISO 400y'); a.end('MENU')

def white():
    """White balance chosen in the menu."""
    a = Camera(); a.run(16000)
    for k, code, text in (4, 0xb, 'WB 10000Ky'), (5, 1, 'WB FINEy'), (6, 2, 'WB SHADEy'), (7, 3, 'WB FLUO 1y'), (9, 5, 'WB FLUO 3y'), (10, 6, 'WB TUNGSTENy'), (11, 7, 'WB WATERy'), (1, 8, 'WB CUSTOM 1y'), (3, 10, 'WB CUSTOM 3y'):
        a = Camera(); a.run(14000); a.keys(f'menu/1700 down*6 right/1500 down*{k}'); a.picture(f'white-{k}'); a.keys('left/1500'); a.c.half_press(); a.run(400); a.c.half_press(False); a.run(4000)
        got = a.c.read(0x119f2b2, 1)[0]; a.shown(f'white balance {k} of the menu, byte {got}', text); check('its number', got == code, got)
    a = Camera(); a.run(14000); a.keys('menu/1700 down*6 right/1500 down*4 menu/1500 down*6'); a.picture('white-kelvin'); print('    six below 10000 K:', a.c.read(0x119f2b3, 1).hex()); a.end('WHITE')

CASE = dict(MENU=menu, APERTURE=aperture, WHITE=white, AUTO=auto, START=start, EACH=each, LIMITS=limits, PRESS=press, FINDER=finder, TURNED=turned, FILM=film, PLAYBACK=playback)
for name in CASES: print(name); CASE[name]()
print(f'{bad} wrong'); sys.exit(bool(bad))
