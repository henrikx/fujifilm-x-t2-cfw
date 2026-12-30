#!/usr/bin/env python3
"""UltraTrack in AF-S in the whole emulated camera, started from the card's file (ultratrack/docs/ultratrack-af-s.md). guide.py runs these scenes by their names, SCENES; one alone:

  emulator/python.sh ultratrack/emulator/guide.py SCENE BUILD       BUILD: with the long file, as locked-long

Made up: that a measurement succeeds (s.good), and the pictures: something with detail that moves together with what is behind it, as when one recomposes. Wrong is: a point beside the subject after
letting go, a request or an order to the lens that is not Fuji's, a square that is not at the subject, a next press that asks for nothing, more than one move for each time, anything written to flash.
"""
import collections, os, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', '..', d) for d in ('all', 'menu', 'card', 'emulator')]
import camera
from follow import RUNNING

AF_L, AE_L, STEP = (6, 4), (6, 2), 22.4
CHOSEN, POINT, AREA_SIZE = (0x119357e, 0x1194ca2, 0x122134e), 0x119f2e8, 0x119f2ea
REQUEST, RESULT, SEND_EVENT, SETTINGS_SENT, PLACE = 0x1769fc8, 0x1769a44, 0xbf9df4, 0x14e5510, 0x154f9d8
LENS = 0xd49634, 0xd493f4, 0xd49324                       # lens.py: the original's orders to the lens
FLASH = 0xce3da4, 0xce3f28
FOCUS, PRIORITY = 0x10c7600, 0x10c8900                  # of the last measurement: 2 found; may the shutter go without it: 1 no
KIND, INDEX = 0x1d20c84, 0x1b1d78c
REQUEST_POINT, START = 0xd2e2c4, 0x18879d0               # r1: the point of the request that begins; r2, r3: where the follower is to start

def clouds(seed, w=1600, h=1200):
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]); f[0, 0] = 1
    a = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(h, w))) / f ** 1.1)
    return np.clip(120 + 40 * (a - a.mean()) / a.std(), 30, 210)

class Single:
    def __init__(s, build, focus='S', chosen=1):
        os.environ['ALL_BUILT'] = os.path.join(HERE, '..', '..', build if '/' in build else 'work/all-' + build)
        import files, try_card
        s.start = try_card.Start(files.read('ffboot.bin')); s.c = c = s.start.c; s.sym = files.symbols('follower')
        s.values = files.symbols('page')['HIGHEST'] + 1          # of AF-S ON RELEASE: over 4 with FOCUS + RETURN, over 2 with MOVE + FOCUS (menu/page.S)
        s.switch(focus)
        s.world = np.stack([clouds(k) for k in range(3)], 2)
        y, x = np.mgrid[-45:45, -45:45]
        on = np.hypot(x, y) < 40
        s.world[555:645, 755:845][on] = clouds(9)[:90, :90][on][:, None] * [.35, .6, 1.15] + [0, 10, 40]
        s.count, s.good, s.steps, s.wrong, s.presses, s.zero = collections.Counter(), True, [], [], 0, 0
        s.look(320, 240)
        s.start.run(17000)
        s.zero, s.built = c.ms, build
        for at in CHOSEN if chosen is not None else (): c.write(at, [chosen])          # in use, confirmed, for flash
        def add(at, name): s.stops[at] = lambda core: s.count.update([name])
        s.stops = {RESULT: s.result}
        for at in LENS[:2]: add(at, 'lens')
        s.stops[LENS[2]] = lambda core: s.count.update(['lens'] if s.c.reg(core, 'r1') & 0xffff else [])        # by how much; the firmware also sends 0
        for at in FLASH: add(at, 'flash')
        s.stops[REQUEST] = lambda core: s.count.update(['requests' if s.c.word(KIND + 0x2c * s.c.word(INDEX, 'B') + 4) & 4 else 'metering only'])       # bit 2: focus too
        add(SETTINGS_SENT, 'settings'); add(PLACE, 'moves'); add(0xc3c340, 'exposures'); add(0x1885258, 'follower on')
        s.stops[0x17b059c] = lambda core: s.count.update([f'end {c.reg(core, "lr") - 4:x}'])
        s.stops[SEND_EVENT] = lambda core: s.count.update(['events'] if c.reg(core, 'r0') == 0x33 else [])
        s.go(300)
    def switch(s, mode):
        for pin, high in zip((9, 10), camera.FOCUS[mode]): s.c.pin((10, pin), bool(high))
    def result(s, core):
        p = s.c.reg(core, 'r0')
        s.count['results'] += 1
        if s.good: s.c.write(p, bytes((1, 1, 0, 0)) + struct.pack('<3hB', 500, 500, 0, 1))
    def look(s, x, y):
        """The subject is at (x, y) of the 640x480 working picture."""
        s.at = x, y
        l, t = 800 - round(x), 600 - round(y) + 27
        pixels = s.world[t:t + 426, l:l + 640].astype(np.uint8)[::-1].tobytes()
        s.c.b.set_scene_picture(bmp=b'BM' + struct.pack('<IIIIiiHHIIiiII', 54 + len(pixels), 0, 54, 40, 640, 426, 1, 24, 0, len(pixels), 2835, 2835, 0, 0) + pixels)
    def go(s, ms): s.c.run(ms, s.stops)
    def turn(s, x, y, ms=1000):
        a, b = s.at
        n = max(1, round(ms / 33))
        for k in range(1, n + 1):
            e = (1 - np.cos(np.pi * k / n)) / 2
            s.look(a + (x - a) * e, b + (y - b) * e); s.go(33)
    def say(s, *text): s.steps.append(f'{s.c.ms - s.zero:7.0f} ' + ' '.join(map(str, text)))
    def bad(s, *text): s.say('WRONG:', *text); s.wrong.append(s.steps[-1])
    def point(s): return struct.unpack('2b', s.c.read(POINT, 2))
    def recorded(s):
        p = camera.SETTINGS + s.c.word(0x10c2fe0) * camera.SETTINGS_LEN
        return s.c.word(p + 4) - 12, 6 - s.c.word(p + 8)
    def place(s):
        k = STEP * (1 + (s.c.word(0x119f2bc, 'B') == 5))        # in Wide/Tracking the menus count in steps of 91 points
        x, y = s.point(); return 320 + k * x, 240 - k * y
    def square(s):
        w = s.c.word(s.sym['square_side']); return (w >> 10 & 2047) / 2, (w >> 21) / 2, w >> 8 & 1
    fine = False                                                # the camera starts with 91 points
    def nearest(s):
        coarse = not s.fine
        k = STEP * (1 + coarse); x, y = s.at
        return tuple(int(np.clip(round(v / k), -m, m)) * (1 + coarse) for v, m in ((x - 320, 12 >> coarse), (240 - y, 6 >> coarse)))
    def task(s, core): return s.c.word(s.c.word(RUNNING + 4 * core) + 0xcc)
    frames = None,
    def show(s, frames, ms, extra): s.c.run(ms, s.stops | extra)
    def call(s, address, *args):
        import af_s
        af_s.Probe.call(s, address, *args)
    def lever(s): s.call(SEND_EVENT, 0x33, 0)
    def drive(s, position):
        """The drive dial, as in room/survey.py."""
        low, high = sorted(struct.unpack('<HH', s.c.read(s.c.word(camera.CONFIGURATION) + 0x37c0 + 4 * position, 4)))
        s.c.b.xpp_adc_input('adc', 1, (low + high) // 2); s.go(2500); s.say('drive', hex(s.c.word(0x119f25c, 'B')))
    # ---- what the user does; each returns nothing and tells what is wrong
    def buttons(s, what):
        s.c.pin(AF_L, not set(what) & set('BL')); s.c.half_press('S' in what); s.c.pin(camera.S2, 'F' not in what)
    def press(s, what='S', ms=600, subject=True, asks=1):
        """subject: it is where the point is."""
        if subject: s.look(*s.place()); s.go(100)
        s.before, s.presses = s.count.copy(), s.presses + 1
        s.buttons(what); s.go(ms)
        n = s.count['requests'] - s.before['requests']
        s.say(f'PRESS {s.presses} ({what}), point {s.point()}: {n} requests')
        if asks is not None and n != asks: s.bad(f'{n} requests at the press, not {asks}')
        s.held = s.count.copy()
    def still(s, near=16):
        """Held: nothing is asked for, the square is at the subject."""
        for name in 'requests', 'lens', 'moves':
            if s.count[name] != s.held[name]: s.bad(f'{name} during the lock: {s.count[name] - s.held[name]}')
        x, y, unsure = s.square()
        s.say(f'subject at {s.at[0]:.0f}, {s.at[1]:.0f}, square {x}, {y}' + ' white' * unsure)
        if near is not None and max(abs(x - s.at[0]), abs(y - s.at[1])) > near: s.bad(f'the square is at {x}, {y}')
    def let_go(s, want, ms=500, moves=1):
        """want: the point after it; None: whatever it was."""
        was, before = s.point(), s.count.copy()
        s.buttons(''); s.go(ms)
        want = want or was
        n = s.count['moves'] - before['moves']
        s.say(f'LET GO: point {was} to {s.point()}, recorded {s.recorded()}, {s.count["events"] - before["events"]} events, {n} moves')
        if s.point() != want or s.recorded() != want: s.bad(f'the point is at {s.point()}, recorded {s.recorded()}, not {want}')
        if n != (moves if want != was else 0): s.bad(f'{n} moves of the point')
        if s.c.word(0x1cfb398, 'B') and s.sym and s.running(): s.bad('the follower goes on')
        if s.count['flash']: s.bad('flash is written')
    def running(s): return s.c.word(0x1cfb398, 'B')
    def round(s, x, y, what='S', ms=1000):
        s.press(what); s.turn(x, y, ms); s.go(200); s.still(); s.let_go(s.nearest())
    def end(s):
        if s.c.b.failure() not in (None, 'null'): s.bad('failure', str(s.c.b.failure())[:200])
        return s.steps, s.wrong, s.presses, dict(s.count)

PLACES = (450, 155), (190, 325), (320, 240), (545, 150), (95, 330)

def af_s_turns(s):
    """Focus, recompose, let go, five times; each next one starts at the subject's new point."""
    for k, at in enumerate(PLACES):
        s.press(); s.turn(*at); s.go(200); s.still(); s.c.screenshot(f'single-{k}-held'); s.let_go(s.nearest())
        s.c.screenshot(f'single-{k}-after')

def keys(s, names, wait=700):
    for n in names.split():
        s.c.key(n); s.go(150); s.c.key(n, False); s.go(wait)

def choose(s, moves, name, first=False):
    """In the menu's list; the cursor starts on the mode in use."""
    keys(s, ('menu left down right down right ' if first else 'menu right ') + moves); s.c.screenshot('single-list-' + name); keys(s, 'menu menu menu'); s.go(1500)
    s.say(name, 'the bytes', [s.c.read(a, 1)[0] for a in CHOSEN], 'mode', s.c.word(0x119f2bc, 'B'))

def af_s_menu(s):
    """Off until it is chosen in the list of AF-S, off again when single point is."""
    for a in CHOSEN: s.c.write(a, [0])
    def plain(what):
        s.press(); s.turn(450, 155); s.go(200); s.still(None); s.let_go(None)
        if s.count['follower on'] != s.before['follower on'] or s.count['events'] != s.before['events']: s.bad('ours runs with', what)
    plain('nothing chosen')
    choose(s, 'down down down', 'ultratrack', first=True)
    if [s.c.read(a, 1)[0] for a in CHOSEN] != [1, 1, 1] or s.c.word(0x119f2bc, 'B') != 2: s.bad('not chosen')
    s.round(450, 155)
    choose(s, 'up up up', 'single')
    if s.c.read(CHOSEN[0], 1)[0] or s.c.word(0x119f2bc, 'B') != 2: s.bad('single point not chosen')
    plain('single point chosen')

RELEASE, ON_SCREEN = (0x119357f, 0x1194ca3, 0x122134f), 0x11802c0         # AF-S ON RELEASE: 0 and anything unknown MOVE POINT, 2 MOVE + FOCUS, 4 FOCUS + RETURN
ORDER = 0, 2, 4
def af_s_page(s):
    """The page ULTRATRACK under AF/MF SETTING: each value chosen with OK, BACK keeps the one before, out of it with every button; the other pages are as ever. Pictures: single-page-*.png."""
    kept = lambda: [s.c.read(a, 1)[0] for a in RELEASE]
    others = lambda: s.c.read(RELEASE[1] - 0xd03, 0xd03) + s.c.read(RELEASE[1] + 1, 0xa00)
    AF_MF, USER = 0xecdd44, 0xea756c
    order = [v for v in ORDER if v < s.values]
    def where():
        node = s.c.word(ON_SCREEN); above = s.c.word(node + 12)
        return {AF_MF: 'tab', USER: 'user setting'}.get(node) or {AF_MF: 'page'}.get(above) or ('values' if above and s.c.word(above + 12) == AF_MF else hex(node))
    def at(want):
        if where() != want: s.bad('not', want, 'but', where())
    def leaf(to):
        """From the page into the values, and the cursor to that one."""
        now = kept()[0]; keys(s, 'right'); at('values'); n = order.index(to) - order.index(now if now in order else 0); keys(s, ('down ' if n > 0 else 'up ') * abs(n))
    def half(): s.c.half_press(); s.go(300); s.c.half_press(False)
    def page(first=False):
        """The menu again, which opens where it was left: after a page, not after a list, in its first row, as with the firmware's own."""
        keys(s, 'menu', 2500); s.say('the menu opens at', where())
        if where() == 'values': keys(s, 'back', 2500); s.say('and BACK', where())
        if where() == 'tab': keys(s, 'down ' * 16 * first + 'right')
        at('page')
    if kept() != [0, 0, 0]: s.bad('not MOVE POINT at first', kept())
    keys(s, 'menu left down right ' + 'down ' * 16); at('tab'); s.go(500); s.c.screenshot('single-page-tab')
    keys(s, 'right'); at('page'); s.go(500); before = others()
    for v in (*order, *order[::-1], *order[1:], order[1]):
        s.c.screenshot(f'single-page-{kept()[0]}'); leaf(v); s.go(1500); s.c.screenshot(f'single-page-list-{v}'); keys(s, 'menu', 2500); at('page')
        s.say('chosen', v, kept())
        if kept() != [v] * 3: s.bad('not kept', kept())
    if len({open(os.path.join(camera.OUT, f'single-page-{v}.png'), 'rb').read() for v in order}) != len(order): s.bad('the row does not show each value')
    was = kept(); leaf(order[-1]); keys(s, 'back', 2500); s.say('BACK', kept(), where())
    if kept() != was or was == [order[-1]] * 3: s.bad('BACK changed it', kept())
    at('page'); keys(s, 'back', 2500); at('tab')
    if others() != before: s.bad('other settings changed', [hex(i) for i, (a, b) in enumerate(zip(before, others())) if a != b][:20])
    for a in RELEASE: s.c.write(a, [0])
    ways = {'half': half, 'play': lambda: keys(s, 'play'), 'menu': lambda: keys(s, 'menu'), 'AF-L': lambda: (s.buttons('L'), s.go(300), s.buttons('')), 'switch': lambda: (s.switch('C'), s.go(1500), s.switch('S')),
            'q': lambda: keys(s, 'q'), 'back': lambda: keys(s, 'back back back back')}
    camera.KEYS['q'] = 14332
    top = False
    for out in ways:
        for deep in 1, 0:
            half(); s.go(3000); page(top)
            if deep: leaf(2)
            ways[out](); s.go(3000); top = where() == 'page'; state = s.c.word(0x1218a70, 'B'); s.say('out with', out, 'of the', ('page', 'values')[deep], kept(), 'state', state); s.c.screenshot(f'single-page-out-{out}-{deep}')
            if state != (4 if out == 'play' else 3): s.bad('state', state)
            half(); s.go(3000); n = s.count['requests']
            for _ in range(3): half(); s.go(2500)
            if s.count['requests'] == n: return s.bad('the camera takes no press any more')
            if len(set(kept())) != 1: s.bad('the three copies differ', kept())
            for a in RELEASE: s.c.write(a, [0])
    s.c.half_press(); s.go(300); s.c.half_press(False); s.go(3500)
    s.press(asks=None); s.buttons(''); s.go(1500); s.round(450, 155)
    page(top); keys(s, 'back', 2500); at('tab'); keys(s, 'left down down down down right right', 1200); at('user setting'); s.c.screenshot('single-page-user-setting')

def af_s_names(s):
    """The name wherever the chosen mode is shown: pictures only (single-name-*.png)."""
    shot = lambda n: s.c.screenshot('single-name-' + n)
    keys(s, 'menu left down right down'); shot('row'); keys(s, 'right'); shot('list'); s.go(1500); shot('list-later'); keys(s, 'menu'); s.go(1000); s.c.half_press(); s.go(300); s.c.half_press(False); s.go(2500)
    keys(s, 'up'); shot('button'); s.go(1500); shot('button-later'); keys(s, 'menu'); s.go(2500)
    KEYS = camera.KEYS; KEYS['q'] = 14332
    keys(s, 'q'); s.go(800); shot('q')
    for k in range(1, 5): keys(s, 'right'); shot(f'q-{k}')
    s.say('mode', s.c.word(0x119f2bc, 'B'), [s.c.read(a, 1)[0] for a in CHOSEN])

def back_button(s):
    """The AF-L button is set to AF-ON, in the camera's own list."""
    keys(s, 'back', 500); s.c.key('back'); s.go(3000); s.c.key('back', False); s.go(500)
    keys(s, 'down ' * 7 + 'right down down menu'); s.go(1000); s.c.half_press(); s.go(400); s.c.half_press(False); s.go(6000)
    for _ in 1, 2: keys(s, 'back', 4500)

def and_then(s, what, at=None, ms=400, near=16):
    """Something else is held in the same lock, and then he turns on: still no focusing since the first press, and the square stays at the subject."""
    s.buttons(what); s.go(ms); s.say('NOW', what); s.still(near)
    if s.c.word(FOCUS, 'B') != 2: s.bad('no longer said to be in focus')
    if at: s.turn(*at, 500); s.go(200); s.still(near)

def af_s_af_on(s):
    """AF-ON instead of the half press, four times; then, SHUTTER AF on, half presses while it is held: they only meter, and the square stays. All ways of letting go."""
    back_button(s)
    for at in PLACES[:4]: s.round(*at, 'B')
    s.press('B'); s.turn(320, 240); s.go(200); s.still()
    and_then(s, 'BS', PLACES[1]); s.c.screenshot('single-af-on-half'); and_then(s, 'B', PLACES[0])
    for ms in 60, 150, 300: and_then(s, 'BS', ms=ms); and_then(s, 'B', ms=ms)
    and_then(s, 'BS', (400, 200)); and_then(s, 'B', PLACES[1]); s.let_go(s.nearest())                          # the shutter button first
    s.press('B'); s.turn(*PLACES[0]); s.go(200); and_then(s, 'BS'); and_then(s, 'S', PLACES[2], 600); s.let_go(s.nearest())       # AF-ON first: the half press goes on holding
    s.press('B'); s.turn(*PLACES[1]); s.go(200); and_then(s, 'BS', PLACES[2]); s.let_go(s.nearest())        # both at once
    s.round(*PLACES[0], 'B'); s.round(320, 240)

def af_s_af_on_photo(s):
    """AF-ON holds, he composes and takes pictures: straight through, from the half press, and with AF-ON let go before."""
    back_button(s)
    def photo(what, then, priority=1, ms=300):
        s.c.write(PRIORITY, [priority]); n = s.count['exposures']; s.buttons(what); s.go(ms); s.buttons(then); s.go(2500)
        s.say(what, s.count['exposures'] - n, 'exposures, priority on', ('RELEASE', 'FOCUS')[s.c.word(PRIORITY, 'B')])
        if s.count['exposures'] == n: s.bad('no picture')
        s.still(None)
        s.turn(190, 325, 800); s.go(400); s.still()
    s.press('B'); s.turn(*PLACES[0]); s.go(200); s.still(); photo('BSF', 'B', 0); photo('BSF', 'B'); photo('BSF', 'BS'); and_then(s, 'B'); s.let_go(s.nearest(), 1500)
    s.press('B'); s.turn(*PLACES[2]); s.go(200); s.still(); and_then(s, 'BS'); photo('BSF', 'BS'); s.let_go(s.nearest(), 1500)
    s.press('B'); s.turn(*PLACES[0]); s.go(200); s.still(); and_then(s, 'BS'); and_then(s, 'S'); photo('SF', 'S'); s.let_go(s.nearest(), 1500)
    s.drive(6)                                                  # a burst
    s.press('B'); s.turn(*PLACES[0]); s.go(200); s.still(); photo('BSF', 'BS', ms=900); photo('BSF', 'B', ms=900); s.let_go(s.nearest(), 1500)
    s.round(320, 240, 'B'); s.round(190, 325)

def af_s_af_on_fails(s):
    """AF-ON finds no focus: a half press focuses as ever. And AF-ON pressed anew without success after a good one, also while the half press still holds that one."""
    back_button(s)
    for again in 0, 1:
        if again: s.round(*PLACES[0], 'B')
        s.good = False; s.press('B'); s.turn(400, 200, 300); s.good = True
        s.press('BS'); s.turn(*PLACES[1 + again]); s.go(200); s.still(); s.let_go(s.nearest())
    s.press('B'); s.turn(450, 155, 500); s.buttons('BS'); s.go(700); s.buttons('S'); s.go(700)              # the half press holds on; AF-ON anew finds nothing, the shutter is let go: now nothing is in focus
    s.good = False; s.buttons('BS'); s.go(900); s.good = True; s.buttons('B'); s.go(700)
    s.press('BS'); s.turn(*PLACES[1]); s.go(200); s.still(); s.let_go(s.nearest())

def af_s_af_l(s):
    """AF-L pressed in the lock, with the half press and AF-ON, and the button let go: ours ends and the point moves at once, with AF-L still on. The focus stays locked: no request, nothing to the lens. Then
    AF-L let go: nothing more. A press while AF-L is on; AF-L alone: nothing of ours. With MOVE + FOCUS too: the point only."""
    AF_L_ON = 0x121ac56
    for value, at in (0, PLACES[0]), (0, PLACES[1]), (2, PLACES[0]):
        release(s, value); s.press(); s.turn(400, 200, 500); s.buttons('SL'); s.go(300); s.turn(*at); s.go(200); s.still(); want, seen = s.nearest(), s.count.copy()
        s.buttons('L'); s.go(1200); s.c.screenshot('single-af-l')
        s.say(f'let go with AF-L on: point {s.point()}, recorded {s.recorded()}, follower {s.running()}, AF-L {s.c.word(AF_L_ON, "B")}, focus {s.c.word(FOCUS, "B")}', dict(s.count - seen))
        if s.point() != want or s.recorded() != want or s.running(): s.bad('not moved, or still following')
        if s.c.word(AF_L_ON, 'B') != 2 or s.count['requests'] != seen['requests'] or s.count['lens'] != seen['lens']: s.bad('the focus is not left alone')
        seen = s.count.copy(); s.buttons(''); s.go(1500)
        if s.count['requests'] != seen['requests'] or s.count['moves'] != seen['moves'] or s.point() != want or s.c.word(AF_L_ON, 'B') != 1: s.bad('something comes when AF-L is let go')
    release(s, 0); s.round(320, 240)
    s.press(); s.turn(*PLACES[0]); s.go(200); s.buttons('SL'); s.go(300); s.buttons('L'); s.go(1000); n = s.count['requests']; s.buttons('SL'); s.go(600)
    s.say('a half press with AF-L on:', s.count['requests'] - n, 'requests, follows', s.running()); s.turn(320, 240); s.go(200); want = s.nearest() if s.running() else s.point(); s.buttons('L'); s.go(1200)
    s.say('point', s.point()); s.buttons(''); s.go(1000)
    if s.point() != want or s.running(): s.bad('not at', want)
    s.look(*s.place()); s.press('L', asks=0); s.turn(400, 200); s.go(200); s.still(None); s.let_go(None)
    s.round(*PLACES[0]); s.round(320, 240)

def af_s_ae_l(s):
    """AE-L on: the point and our focus follow the subject all the same, and the locked exposure stays, that of live view and of the picture. SPOT with INTERLOCK SPOT AE (on from the start), where the meter goes
    with the point: the light he meters is made up here, twelve times as strong at the right as at the left. Without AE-L the exposure follows the point: that shows that this would be seen. Then the light goes down
    to a tenth. The other ways to meter: docs/ultratrack-af-s.md."""
    READING, LIVE, SPOT, DIAL = 0x1c21ac4, 0x1d6fa6e, 0x1360, 2; light, before, seen = [1.], [0], []
    def shorts(at, n): return struct.unpack(f'<{n}h', s.c.read(at, 2 * n))
    def exposure(): r, (shutter, sensitivity) = shorts(READING, 18), shorts(LIVE, 2); return sensitivity - shutter, sum(r[6:10]) - r[1]
    def reading(core): r = shorts(READING, 10); seen.append(sum(r[6:10]) - r[1])            # of the coming photo
    def meter(core):
        """One result: the sums of the spot's window, as they would be with the exposure of the result before."""
        e, before[0] = before[0], exposure()[0]
        if s.c.reg(core, 'r0'): return
        at = s.c.reg(core, 'r1') + SPOT; k = light[0] * 1200 * 2 ** (3.6 * (12 + s.recorded()[0]) / 24 + e / 100) / 400
        s.c.write(at, struct.pack('<8I', *(min(int(v * k), 2 ** 32 - 1) for v in struct.unpack('<8I', s.c.read(at, 32)))))
    s.stops[0x1836ee0] = meter; s.stops[0x16058e8] = reading
    for dial in (5, 1010), (6, 1010), (7, 542), (DIAL, 300): s.c.b.xpp_adc_input('adc', *dial)          # all on A, no compensation, SPOT
    def lock(on, both=False): s.c.pin(AE_L, not on); s.c.pin(AF_L, not (on and both)); s.go(400)
    def round(q, value, k, what, ae, both=False):
        release(s, value); s.look(*s.place()); s.go(3000); home = s.point()
        if ae: lock(True)
        s.press(what, subject=False, asks=None); s.turn(*PLACES[k]); s.go(200); s.still(); want = s.nearest(); seen.clear(); s.go(100); was = exposure()[0], seen[-1]
        if both: s.c.pin(AF_L, False); s.go(300); q.t = s.c.ms; q.ours.clear(); q.requests.clear(); s.c.half_press(False); s.go(1500)
        else: q.let_go()
        seen_ = set(seen); s.say(f'value {value}, {what}, AE-L {ae}, both {both}: ours {q.ours} at {q.requests}, point {s.point()}, recorded {s.recorded()}; exposure {was} to {exposure()[0], seen[-1]}')
        if s.point() != (home if value == 4 else want) or s.recorded() != s.point() or (q.requests != [want]) == (value != 0 and not both): s.bad('not moved, or not focused there')
        if not ae: return was[1], seen[-1]
        if s.c.word(0x121ac57, 'B') != 2: s.bad('AE-L is not on')
        light[0] = .1; s.go(1500); n = s.count['exposures']; s.c.half_press(); s.c.pin(camera.S2, False); s.go(150); s.c.half_press(False); s.c.pin(camera.S2, True); s.go(2500); light[0] = 1.
        if seen_ | set(seen) != {was[1]}: s.bad('the locked exposure is another', was, sorted(seen_ | set(seen)))
        if s.count['exposures'] == n: s.bad('no picture')
        lock(False); s.go(2500)
    s.go(1500); at = camera.SETTINGS + s.c.word(0x10c2fe0) * camera.SETTINGS_LEN; used = s.c.word(at + 0xa1, 'B'), s.c.word(at + 0xde, 'B'); s.say('metering', used[0], 'interlock', used[1])
    if used != (1, 1): return s.bad('not SPOT with INTERLOCK')
    q = Focusing(s, 0); round(q, 0, 0, 'S', True, True); round(q, 0, 1, 'S', True); round(q, 2, 0, 'S', True, True)
    back_button(s); s.good = True
    a, b = round(q, 2, 1, 'B', False), round(q, 2, 0, 'B', False)
    if min(abs(x - y) for x, y in (a, b)) < 50: s.bad('the exposure does not follow the point without AE-L:', a, b)
    for value, k, what in (2, 1, 'B'), (2, 0, 'B'), (2, 1, 'S'), (0, 0, 'B'), (4, 1, 'B'): round(q, value, k, what, True)

def af_s_af_l_switch(s):
    """AF-L as a switch (AE/AF-LOCK MODE, setting 0x20, here answered with 1 wherever it is asked for): on while he holds, then let go: as in af_s_af_l, and the next press of AF-L ends the lock."""
    AF_L_ON, n = 0x121ac56, 0
    for at, size in (0x1467b04, 353), (0x1467ba0, 303), (0x14cabd0, 303), (0x14dbc58, 2003), (0x14dbf80, 1400), (0x14df3d0, 698), (0x14df4ac, 1224), (0x14e896c, 498), (0x14f7628, 867), (0x1501e6c, 429), (0x152b9f8, 5234):
        for a in range(at, at + size, 4):
            w = s.c.word(a)
            if w >> 24 == 0xeb and (a + 8 + ((w & 0xffffff ^ 0x800000) - 0x800000) * 4) == 0xb510b8 and 0xe3a00020 in (s.c.word(a - 4 * k) for k in (1, 2, 3)): s.c.write(a, struct.pack('<I', 0xe3a00001)); n += 1
    s.say('places', n)
    for value, at in (0, PLACES[0]), (2, PLACES[1]):
        release(s, value); s.press(); s.turn(400, 200, 500); s.buttons('SL'); s.go(200); s.buttons('S'); s.go(300); s.turn(*at); s.go(200); s.still(); want, seen = s.nearest(), s.count.copy()
        if s.c.word(AF_L_ON, 'B') != 2: return s.bad('AF-L is not on')
        s.buttons(''); s.go(1200); s.say(f'let go with AF-L on: point {s.point()}, follower {s.running()}, AF-L {s.c.word(AF_L_ON, "B")}', dict(s.count - seen))
        if s.point() != want or s.recorded() != want or s.running() or s.c.word(AF_L_ON, 'B') != 2 or s.count['requests'] != seen['requests']: s.bad('not moved, still following, or the focus not left alone')
        seen = s.count.copy(); s.buttons('L'); s.go(200); s.buttons(''); s.go(1500); s.say('AF-L again:', s.c.word(AF_L_ON, 'B'), dict(s.count - seen))
        if s.count['requests'] != seen['requests'] or s.point() != want or s.c.word(AF_L_ON, 'B') != 1: s.bad('something comes when AF-L is let go')
    release(s, 0); s.round(320, 240)

def af_s_short(s):
    """Let go after 20 to 300 ms, before or just after the focus; a press that finds no focus; after each the next one works."""
    for ms in 20, 60, 120, 200, 300:
        s.look(*s.place()); s.go(100); s.before = s.count.copy(); s.buttons('S'); s.go(ms); s.buttons(''); s.go(500)
        s.say(f'{ms} ms:', dict(s.count - s.before))
        if s.count['moves'] != s.before['moves'] or s.running(): s.bad('moved or still running')
    s.good = False
    s.press(); s.turn(450, 155); s.go(200); s.still(None); s.let_go(None)
    s.good = True
    s.round(450, 155)

def af_s_full(s):
    """The full press at once, a picture during the lock, and a burst."""
    s.press('SF', ms=300); s.buttons('S'); s.go(2500); s.turn(450, 155); s.go(300); s.held = s.count.copy(); s.let_go(None if not s.running() else s.nearest(), 1500)
    for what in 'picture', 'burst':
        if what == 'burst': s.drive(6)
        s.press(); s.turn(400, 200, 500); s.buttons('SF'); s.go(300 if what == 'picture' else 900); s.buttons('S'); s.go(2500)
        s.say(what, s.count['exposures'] - s.before['exposures'], 'exposures, runs', s.running())
        s.held = s.count.copy()                                 # Fuji's own request of kind 9 after it is over
        s.turn(190, 325, 1500); s.go(300); s.still(None)
        x, y, _ = s.square()
        if max(abs(x - s.at[0]), abs(y - s.at[1])) > 16: s.bad(f'after the {what} the square is at {x}, {y}')
        s.let_go(s.nearest(), 1500); s.round(320, 240)

def af_s_menus(s):
    """The menu, playback and the lever during the lock: let go there, and back."""
    for name in 'menu', 'play':
        was = s.point(); s.press(); s.turn(400, 200, 500); s.c.key(name); s.go(150); s.c.key(name, False); s.go(1000); s.buttons(''); s.go(1000)
        s.c.half_press(); s.go(300); s.c.half_press(False); s.go(2500)
        s.say('after', name, 'the point is', s.point(), 'follower', s.running())
        if s.running(): s.bad('the follower goes on')
        if name == 'play':                                      # after it Fuji's camera takes no half press at first, without ours too: not until the third one
            for _ in 1, 2: s.buttons('S'); s.go(500); s.buttons(''); s.go(1500)
            if s.point() != was: s.bad('moved long after it was let go')
        s.round(320 if s.point()[0] else 450, 240 if s.point()[0] else 155)

def af_s_lever(s):
    """The point is moved by the lever during the lock."""
    s.press(); s.turn(450, 155); s.go(100); was = s.point(); s.lever(); s.go(300)
    s.say('lever in the lock:', was, 'to', s.point())
    s.let_go(s.nearest() if s.point() == was else s.point(), moves=1 if s.point() == was else 0); s.lever(); s.go(400); s.say('after one step more', s.point()); s.round(320, 240)

def af_s_again(s):
    """Let go, and pressed again just as the point has moved, 0 to 60 ms after it (ultratrack/docs/study/point-press.md). The camera must go on: the next press asks for the focus, and from 20 ms on this one does too;
    sooner Fujifilm's menus still wait for the point to be taken and drop the press, with the lever as well."""
    for k, gap in enumerate((0, 10, 15, 20, 25, 30, 35, 40, 60)):
        s.press(asks=None); s.turn(*((450, 155), (190, 325))[k % 2], 500); s.go(150)
        was, t = s.point(), s.c.ms
        s.buttons('')
        while s.point() == was and s.c.ms - t < 1500: s.go(5)
        took = s.c.ms - t; s.go(gap); asked = []
        for wait in 1000, 1500:
            n = s.count['requests']; s.buttons('S'); s.go(900); asked.append(s.count['requests'] - n); s.buttons(''); s.go(wait)
        s.say(f'moved {was} to {s.point()} after {took:.0f} ms, pressed {gap} ms later: {asked} requests')
        if s.point() == was: s.bad('the point has not moved')
        if not asked[1]: return s.bad(f'{gap} ms after the move: the camera takes no press any more')
        if not asked[0] and gap >= 20: s.bad(f'{gap} ms after the move: the press asks for nothing')

class Quick:
    """Where each focus is asked for, as the request itself has it, and where the follower is told to start: points."""
    def __init__(q, s):
        q.s, q.requests, q.starts, reg, before = s, [], [], s.c.reg, s.stops[REQUEST]
        def request(core): before(core); q.requests.append(None)
        def start(core): q.starts.append((reg(core, 'r2') - 12, 6 - reg(core, 'r3')))
        s.stops |= {REQUEST: request, REQUEST_POINT: q.place, START: start}
    def place(q, core):
        if q.requests and q.requests[-1] is None:
            x, y = struct.unpack('<2i', q.s.c.read(q.s.c.reg(core, 'r1'), 8)); q.requests[-1] = x - 12, 6 - y
    def after(q, gap, what='S', hold=600, focus=True):
        """Let go, wait and press again; the subject stands still. Fujifilm's menus take no press before they are through with the last one, some 150 ms after letting go (the same without ours),
        nor in the first 20 ms after a move of the point (ultratrack/docs/study/point-press.md): then he presses once more. Let go for 20 ms only, it is one press for them."""
        s = q.s; was, want, moves, ends = s.point(), s.nearest(), s.count['moves'], s.count['end 178dfb0']
        s.buttons(''); s.go(gap); q.requests.clear(); q.starts.clear(); moved = s.point() != was
        s.press(what, hold, subject=False, asks=None)
        how = 'moved before it' if moved else 'moved just then' if s.count['moves'] != moves else 'not moved yet'
        if not q.requests and s.count['moves'] != moves: s.say(f'{gap} ms: {how}, the press is dropped'); s.buttons(''); s.go(300); s.press(what, max(hold, 600), subject=False, asks=None)
        if s.count['end 178dfb0'] == ends: return s.say(f'{gap} ms: for the camera he never let go') or want
        s.say(f'{gap} ms: {how}. Focus at {q.requests}, followed from {q.starts}, subject at {want}')
        if focus and (q.requests != [want] or q.starts != [want]): s.bad(f'{gap} ms: not at the subject')
        return want
    def recompose(q, k=0, what='S'): q.s.press(what); q.s.turn(*PLACES[k], 500); q.s.go(150)
    def round(q, x, y, what='S'): q.s.press(what); q.s.turn(x, y); q.s.go(200); q.s.still(); q.s.let_go(q.s.nearest(), 900)        # the ui may draw nothing for 0.4 s at rest: the move waits for it

def quick(s, gaps, what='S'):
    """Focus, recompose, let go, press again after so many ms and recompose, let go: the focus and the square are at the subject each time, and the point is moved once in the end."""
    q = Quick(s)
    for k, gap in enumerate(gaps):
        q.recompose(k % 2, what); s.still(); q.after(gap, what); s.still()
        s.turn(*PLACES[3 + k % 2], 700); s.go(200); s.still(); s.let_go(s.nearest(), 900); q.round(*PLACES[2], what)
    return q

def af_s_quick(s):
    """Pressed again 20 to 300 ms after letting go, mostly before the point has moved."""
    quick(s, (20, 60, 100, 150, 170, 200, 230, 245, 260, 300))

def af_s_quick_on(s):
    """The same with AF-ON; and the one after the other."""
    back_button(s); q = quick(s, (20, 60, 100, 150, 200, 240), 'B')
    for one, other in 'BS', 'SB':
        q.recompose(0, one); q.after(200, other); s.still(); s.turn(*PLACES[1], 500); s.go(200); s.still(); s.let_go(s.nearest(), 900); q.round(320, 240)

def af_s_quick_more(s):
    """Three presses in a row, the ones between short; the second not recomposed; a full press; the subject not found at the second; the lever between."""
    q = quick(s, (200,))
    for hold in 60, 150, 300:                                   # so short that there may be no focus yet: what counts is the third
        q.recompose(); q.after(200, hold=hold, focus=False); q.after(200); s.still(); s.turn(*PLACES[1], 500); s.go(200); s.still(); s.let_go(s.nearest(), 900); q.round(320, 240)
    q.recompose(); want = q.after(200); s.still(); s.let_go(want, 900); q.round(320, 240)
    q.recompose(); n = s.count['exposures']; want = q.after(200, 'SF', 300); s.buttons('S'); s.go(2500)
    s.say('full press:', s.count['exposures'] - n, 'exposures')
    s.held = s.count.copy(); s.let_go(want, 1500); q.round(320, 240)
    q.recompose(); s.good = False; want = q.after(175, focus=False); s.good = True; s.let_go(want, 900); q.round(320, 240)
    for gap in 180, 400:                                        # his step comes before ours, and after it
        q.recompose(); was = s.point(); s.buttons(''); s.go(gap); s.lever(); s.go(300); at = s.point(); q.requests.clear(); s.press(subject=False)
        s.say(f'lever {gap} ms after letting go: point {was} to {at}, focus at {q.requests}')
        if q.requests != [at] or at == was: s.bad('not where he moved it')
        s.let_go(at, 900); q.round(320, 240)

def af_s_colours(s):
    """The colours in AF-S, a picture of each. Gave up at the firmware's own frame, with half press and AF-ON; then our square in the lock, the subject seen and not. The emulator has an answer after some
    ms, before anything is drawn: for the pictures of the search the camera's word for it is held as it is while searching."""
    said = lambda what: s.say(what, f'word {s.c.word(0x22e7b78):#x}, AF-ON done {s.c.word(0x121a1d5, "B")}, status {s.c.word(0x10c7601, "B")}, follower {s.running()}, square colour bits {s.c.word(s.sym["square_side"]) >> 8 & 3}')
    def fail(core):
        s.count['results'] += 1; s.c.write(s.c.reg(core, 'r0'), bytes((0, 0, 2, 2)))
    import files
    back_button(s)
    for what, name, at, searching in ('S', 'half', 0x22e7b78, struct.pack('<I', 0x2000)), ('B', 'af-on', 0x121a1d5, b'\1'):
        s.look(*s.place()); s.go(300); s.stops[RESULT] = fail; t, n = s.c.ms, s.count['results']; s.buttons(what)
        while s.c.ms - t < 1500 and s.count['results'] == n: s.go(5)
        s.say(f'{name}: result after {s.c.ms - t:.0f} ms'); s.go(1200); said(f'{name}: gave up'); s.c.screenshot(f'colour-red-{name}')
        if s.running(): s.bad('followed without focus')
        hook = files.symbols('square')['hook_frame']                           # as each frame is drawn: the ui writes the word anew between two
        s.stops[hook] = lambda core: s.c.write(at, searching)
        for _ in range(60): s.c.write(at, searching); s.go(5)
        said(f'{name}: searching, held so'); s.c.screenshot(f'colour-orange-{name}'); del s.stops[hook]; s.buttons(''); s.go(1500); s.c.screenshot(f'colour-let-go-{name}'); s.stops[RESULT] = s.result
    s.press('S'); s.go(600); said('the lock'); s.still(); s.c.screenshot('colour-green')
    world = s.world; s.world = np.full_like(world, 90); s.look(*s.at); s.go(900); said('the subject is gone'); s.c.screenshot('colour-white')
    s.world = world; s.look(*s.at); s.go(900); said('and back'); s.buttons(''); s.go(1500)

def release(s, value):
    for a in RELEASE: s.c.write(a, [value])

class Focusing(Quick):
    """MOVE + FOCUS. ours: each half press of our own, pressed (2) and let go (1), with the time after letting go."""
    def __init__(q, s, value=2):
        super().__init__(s); release(s, value); q.ours, q.t = [], 0
        def ours(address, at, number, what):
            def seen(core):
                if s.c.word(s.c.reg(core, 'r0') + at) == number: q.ours.append((what, round(s.c.ms - q.t)))
            s.stops[address] = seen
        ours(0x15c69d4, 8, 0x20a0000, 2); ours(0x15c6a30, 0, 0x20b0000, 1)
    def let_go(q, ms=1500):
        q.white = q.s.square()[2]; q.t = q.s.c.ms; q.ours.clear(); q.requests.clear(); q.starts.clear(); q.s.buttons(''); q.s.go(ms)
    def rest(q, want=None, ours=None, home=None):
        """Nothing is held or runs, both sides have that point, and what ours asked for was at it. home: the menus have that one instead (FOCUS + RETURN)."""
        s = q.s; held = [s.c.read(a, 1)[0] for a in (0x1193f76, 0x121ac55, 0x121ac56)]; acts = [a for a, _ in q.ours]
        s.say(f'  ours {q.ours}, focus at {q.requests}, point {s.point()}, held {held}')
        if held != [0, 1, 1] or s.c.word(0x1cf9b48, 'B') or s.running() or acts not in ([], [2, 1]): s.bad('something is left')
        if want is not None and (s.point() != (want if home is None else home) or s.recorded() != want): s.bad(f'the point is at {s.point()}, recorded {s.recorded()}, not {want}')
        if ours is not None and (acts != [2, 1] * ours or q.requests != [want] * ours or q.starts): s.bad('ours not as it should be' if ours else 'ours asks')

def af_s_focus(s):
    """MOVE + FOCUS: AF-ON let go, the point moves and the camera focuses there once; also where he did not turn, and when it finds nothing. After a half press alone too, but not when a picture was taken in it."""
    back_button(s); q = Focusing(s)
    for k, at in enumerate((*PLACES[:3], PLACES[0])):
        s.good = True; s.press('B'); s.turn(*at); s.go(200); s.still(); want = s.nearest(); s.good = k != 2; q.let_go(); q.rest(want, 1); s.c.screenshot(f'single-focus-{k}')
    s.good = True; s.press('B'); s.go(300); q.let_go(); q.rest(s.point(), 1)
    def alone(what, ms, then, ours):    # the subject may not be seen just when he lets go: once more then, as nothing would be shown
        for k in range(5):
            s.look(*s.place()); s.go(200); n = s.count['exposures']; s.press(what, ms, subject=False, asks=None); then and s.turn(*PLACES[k % 3]); s.go(200); want = s.nearest(); q.let_go(2500); s.say(what, ms, 'ms alone,', s.count['exposures'] - n, 'exposures', 'white' * q.white)
            if ('F' in what) != (s.count['exposures'] > n): s.bad('a picture or none')
            q.rest(want, ours)
            if not q.white: return
        s.bad('the subject was never seen')
    alone('S', 600, True, 1); alone('S', 600, False, 1); alone('SF', 100, False, 0)
    s.press('SF', 120, asks=None); s.buttons('S'); s.go(2500); s.turn(*PLACES[1]); s.go(300); want = s.nearest(); q.let_go(2500); s.say('a picture, held on and turned', 'white' * q.white); q.rest(want, 0)
    s.press('B'); s.turn(*PLACES[0]); s.go(200); s.buttons('BS'); s.go(400); s.buttons('S'); s.go(400); want = s.nearest(); q.let_go(); q.rest(want, 1)       # AF-ON first, the half press held on
    s.press('B'); s.turn(*PLACES[1]); s.go(200); n = s.count['exposures']; s.buttons('BSF'); s.go(300); s.buttons('B'); s.go(2500); want = s.nearest(); q.let_go(2000); s.say(s.count['exposures'] - n, 'exposures'); q.rest(want, 1)

def shown_frames(s):
    """Each drawing of the frame or our square from now on: (time, colour, where: None is the firmware's own at the menus' point)."""
    import files; out, names = [], {0: 'own', 0x0096ff: 'orange', 0x0000e6: 'red', 0x00c300: 'green'}
    def drawn(core):                                                # single_tick() has answered
        tint, word = s.c.reg(core, 'r0'), s.c.word(s.sym['square_side'])
        out.append((s.c.ms, names.get(tint, hex(tint)), None) if tint != 1 else (s.c.ms, 'red' if word >> 31 else 'white' if word >> 8 & 1 else 'orange' if word >> 9 & 1 else 'green', ((word >> 10 & 2047) / 2, (word >> 21 & 1023) / 2)))
    s.stops[files.symbols('square')['hook_frame'] + 24] = drawn
    return out

def runs(drawn, since):
    """[colour, where, from, to] in ms after that."""
    out = []
    for ms, colour, at in drawn:
        if ms < since: continue
        if out and out[-1][:2] == [colour, at]: out[-1][3] = round(ms - since)
        else: out.append([colour, at, round(ms - since), round(ms - since)])
    return out

def af_s_focus_shown(s):
    """FOCUS + RETURN, what is shown after ours: found, the frame at his own point is green for half a second; not found, our square is red where it searched for a second, and nothing is red at his point. A press in that time
    ends it at the next drawing, focuses or takes its picture as soon as one long after it."""
    back_button(s); q = Focusing(s, 4); home, drawn, begun = s.point(), shown_frames(s), []
    s.stops[0xc3c340] = lambda core: (s.count.update(['exposures']), begun.append(s.c.ms))
    s.stops[0x14e2d24] = s.stops[0x14fca00] = lambda core: begun.append(s.c.ms)                    # the menus ask for his half press, or AF-ON
    def after(k, good, press=None, wait=250):
        for _ in range(4):
            s.good = True; s.look(*s.place()); s.go(1500); s.press('B', subject=False, asks=None); s.turn(*PLACES[k]); s.go(200); s.still(); want = s.nearest(); s.good = good; q.let_go(0)
            while (not q.ours or q.ours[-1][0] != 1) and s.c.ms - q.t < 2000: s.go(1)
            if q.ours: break
            s.say('the subject was not seen: once more')
        since = q.t + q.ours[-1][1]; there = 320 + STEP * want[0], 240 - STEP * want[1]; near = lambda at: at and max(abs(at[0] - there[0]), abs(at[1] - there[1])) <= 2
        s.good = True; s.go(wait); name = 'found' if good else 'not found'
        if press:
            begun.clear(); n = s.count['exposures']; t = s.c.ms; s.buttons(press); s.go(120); s.buttons(''); s.go(1500); showing = runs(drawn, since); late = [round(b - t) for b in begun]
            s.say(f'{name}, {press} {wait} ms after: {showing[:6]}, asked and exposed after {late} ms, {s.count["exposures"] - n} exposures')
            old = [r for r in showing if r[3] > t - since + 60 and r[:2] == showing[0][:2] and r[0] != 'own' and r[2] < t - since + 60]
            if old: s.bad('still shown', old)
            if ('F' in press) != (s.count['exposures'] > n): s.bad('a picture or none')
            s.go(2000); return late
        s.c.screenshot(f'single-shown-{good}'); s.go(2000); seen = runs(drawn, since); s.say(f'{name}: {seen}')
        red_home = [r for r in runs(drawn, q.t) if r[0] == 'red' and r[1] is None]; green = [r for r in seen if r[0] == 'green' and r[1] is None]; red = [r for r in seen if r[0] == 'red' and near(r[1])]
        if red_home: s.bad('red at his own point', red_home)
        if good and (len(green) != 1 or green[0][2] > 150 or not 350 <= green[0][3] <= 510 or red): s.bad('not green for half a second')
        if not good and (len(red) != 1 or red[0][2] > 150 or not 800 <= red[0][3] <= 1010 or [r for r in seen if r[0] == 'green']): s.bad('not red for a second where it searched')
        if s.point() != home or s.recorded() != home: s.bad('not back')
    for good in True, False:
        for k in 0, 1: after(k, good)
        for press in 'S', 'SF', 'B':
            early, usual = after(0, good, press), after(0, good, press, 2500)
            if len(early) != len(usual) or any(abs(a - b) > 45 for a, b in zip(early, usual)): s.bad('later than long after ours, or another number:', early, usual)

def af_s_focus_lost(s):
    """The square is white when AF-ON is let go: the camera still focuses once, where the square last stood. MOVE + FOCUS, and FOCUS + RETURN."""
    back_button(s); q, world = Focusing(s), s.world
    for value in 2, 4:
        release(s, value); home = s.point()
        for k, good in ((0, True), (1, False)):
            s.world = world; s.good = True; s.look(*s.place()); s.go(300); home = s.point(); s.press('B', subject=False, asks=None); s.turn(*PLACES[k]); s.go(200); s.still()
            s.world = np.stack([clouds(n) for n in (20, 21, 22)], 2); s.look(*s.at); s.go(1500)
            x, y, unsure = s.square(); s.say('lost, the square at', x, y, 'white' if unsure else 'green'); s.at = x, y; want = s.nearest(); s.good = good
            if not unsure: s.bad('the square is not white')
            q.let_go(2500); s.good = True
            if value == 2: q.rest(want, 1)
            else:
                q.rest(home, None, home)
                if [a for a, _ in q.ours] != [2, 1] or q.requests != [want]: s.bad('ours not as it should be', q.ours, q.requests, want)
    s.world = world

def af_s_focus_return(s):
    """FOCUS + RETURN: AF-ON let go, the camera focuses once at the subject, and then the point is back at once, found or not. AF-ON focuses at his own point; the
    shutter never focuses, as with SHUTTER AF off, and always takes its picture, also with priority on FOCUS when nothing was found, and while ours searches. The menus' own point never moves."""
    back_button(s); q = Focusing(s, 4); home = s.point(); moves = s.count['moves']
    def go_there(k, good=True, ms=1500):
        s.look(*s.place()); s.go(200); s.press('B', subject=False, asks=None); s.turn(*PLACES[k]); s.go(200); s.still(); want = s.nearest(); s.good = good; q.let_go(0)
        while ms is None and (not q.requests or q.requests[-1] is None) and s.c.ms - q.t < 1500: s.go(1)             # it begins some 80 ms after ours is pressed
        s.go(ms or 0); s.good = True
        if q.white and not q.ours: s.say('the subject was not seen: once more'); q.rest(home, 0, home); return go_there(k, good, ms)
        if ms: q.rest(home, None, home)
        if [a for a, _ in q.ours] != [2, 1][:2 if ms else 1] or q.requests != [want]: s.bad('ours not as it should be', q.ours, q.requests, want)
        if not ms: s.say('ours searches at', q.requests, 'since', round(s.c.ms - q.t), 'ms')
    def asked(what, ms, lens=0):
        q.requests.clear(); n, m, r = s.count['exposures'], s.count['lens'], s.count['requests']; s.buttons(what); s.go(ms); status = s.c.word(FOCUS, 'B'); s.buttons(''); s.go(2500)
        n, m, r = s.count['exposures'] - n, s.count['lens'] - m, s.count['requests'] - r; s.say(f'{what} {ms} ms: {r} focused, {m} orders to the lens, {n} exposures, status {status}, ours {q.ours}, point {s.point()}, recorded {s.recorded()}')
        if (r > 0) != (what == 'B') or what != 'B' and m > lens or s.recorded() != home or s.point() != home or len(q.ours) % 2: s.bad('it focuses, or the point')
        if ('F' in what) != (n > 0): s.bad('a picture or none')
        return n
    asked('S', 600); asked('SF', 120)                                                               # before any AF-ON
    for k in 0, 1: go_there(k); s.c.screenshot(f'single-return-{k}'); asked('S', 600); asked('S', 200); asked('SF', 120); asked('SF', 600)
    s.buttons('S'); s.go(600); s.c.screenshot('single-return-half'); s.say('half press alone: status', s.c.word(FOCUS, 'B'), 'frame', s.c.word(FOCUS + 1, 'B')); s.c.word(FOCUS + 1, 'B') == 2 and s.bad('the dot stays green'); s.buttons(''); s.go(1500)
    go_there(0); s.look(*s.place()); s.go(100); asked('B', 600); q.requests[:1] == [home] or s.bad('not at his own point')         # and ours after it
    for what, ms in ('S', 600), ('SF', 120): go_there(0, ms=None); asked(what, ms, 1)               # while ours searches: the order to the lens is still ours
    def none(core): s.count['results'] += 1; s.c.write(s.c.reg(core, 'r0'), bytes((0, 0, 2, 2)))
    for first in 1, 0:                                                                              # priority on FOCUS, then on RELEASE
        s.stops[0x14ef7b4] = lambda core: s.c.write(PRIORITY, [first]); s.say('priority on', ('RELEASE', 'FOCUS')[first])
        go_there(first); asked('SF', 120)
        for what, ms in ('SF', 120), ('S', 600), ('SF', 600): s.stops[RESULT] = none; s.look(*s.place()); s.press('B', subject=False, asks=None); q.let_go(); s.stops[RESULT] = s.result; s.say('AF-ON found nothing, status', s.c.word(FOCUS, 'B')); asked(what, ms)
    go_there(1, good=False); s.c.screenshot('single-return-none'); asked('S', 600)
    s.look(*s.place()); s.go(200); s.press('B', subject=False, asks=None); s.turn(*PLACES[0]); s.go(200); n = s.count['exposures']; s.buttons('BSF'); s.go(300); s.buttons('B'); s.go(2500); q.let_go(2000); s.say(s.count['exposures'] - n, 'exposures under AF-ON'); q.rest(home, 0, home)
    go_there(0); s.drive(6); asked('SF', 900) >= 4 or s.bad('no burst'); asked('SF', 120)
    if s.count['moves'] != moves: s.bad('the point was moved')
    release(s, 2); s.look(*s.place()); s.go(200); s.press('S', subject=False); s.buttons(''); s.go(1500)      # MOVE + FOCUS: the shutter focuses again

def shutter_af_off(s):
    """SHUTTER AF, AF-S: OFF, by the camera's menu. The AF task asks for it at 0xd32280 (ultratrack/docs/ultratrack-af-s.md), and a half press finds nothing then. The measurements here are made up, so they go by that answer."""
    keys(s, 'menu', 1700); keys(s, 'left', 1300); keys(s, 'down down down down'); keys(s, 'down', 1300); keys(s, 'right', 1500); keys(s, 'down down down'); keys(s, 'right', 1700); keys(s, 'down ' * 9); keys(s, 'right', 1500)
    keys(s, 'right', 1500); keys(s, 'down', 1200); keys(s, 'menu', 1700); s.c.half_press(); s.go(400); s.c.half_press(False); s.go(5000); s.c.half_press(); s.go(400); s.c.half_press(False); s.go(3000)
    s.on = 1; answers = s.answers = []
    def answered(core): s.on = s.c.reg(core, 'r0')
    def result(core):
        kind = s.c.word(KIND + 0x2c * s.c.word(INDEX, 'B'), 'B'); finds = s.good and (s.on == 1 or kind not in (0, 9)); answers.append((kind, s.on, finds))
        if finds: s.result(core)
        else: s.count['results'] += 1; s.c.write(s.c.reg(core, 'r0'), bytes((0, 0, 2, 2)))
    s.stops[0xd322c4] = answered; s.stops[RESULT] = result
    s.say('SHUTTER AF: the menus have', s.c.word(0x119f7cb, 'B'), 'recording side', s.c.word(camera.SETTINGS + s.c.word(0x10c2fe0) * camera.SETTINGS_LEN + 0xe0, 'B'))

def af_s_focus_off(s):
    """SHUTTER AF OFF: ours focuses all the same, and his half press does not."""
    back_button(s); shutter_af_off(s)
    for value in 2, 4:
        q = Focusing(s, value); home = s.point()
        for k in 0, 1:
            for _ in range(4):
                s.look(*s.place()); s.go(200); s.press('B', subject=False, asks=None); s.turn(*PLACES[k]); s.go(200); s.still(); want = s.nearest(); s.answers.clear(); q.let_go(700); status = s.c.word(FOCUS, 'B'); s.c.screenshot(f'single-off-{value}-{k}'); s.go(1500)
                if q.ours: break
            s.say(f'ours {q.ours} at {q.requests}: kind, answer, found {s.answers}, status {status}')
            if status != 2 or not s.answers or not all(a[2] for a in s.answers) or q.requests != [want]: s.bad('ours did not focus')
            home = s.point() if value == 2 else home; q.rest(home); s.answers.clear(); n = s.count['exposures']; s.buttons('S'); s.go(600); s.c.screenshot(f'single-off-{value}-{k}-half'); s.buttons(''); s.go(1500); s.say('his half press:', s.answers, 'status', s.c.word(FOCUS, 'B'))
            if any(a[2] for a in s.answers): s.bad('his press focuses')
            s.buttons('SF'); s.go(120); s.buttons(''); s.go(2500); s.count['exposures'] > n or s.bad('no picture')

def pressed(s, q, what, gaps):
    for k, gap in enumerate(gaps):
        q.recompose(k % 2, 'B'); want = s.nearest(); s.good = k % 3 != 2; q.let_go(gap); acts = [a for a, _ in q.ours]; q.requests.clear(); q.starts.clear(); s.good = True
        s.press(what, 700, subject=False, asks=None); s.say(f'{gap} ms: ours was {acts}, is {q.ours}; focus at {q.requests}, followed from {q.starts}')
        if len(q.ours) % 2: s.bad('ours is still pressed')
        if want not in q.starts[-1:]:
            if acts: s.bad('his press is lost')
            s.say('  the press is dropped'); s.buttons(''); s.go(400); s.press(what, 700, subject=False, asks=None)
            if q.starts[-1:] != [want]: s.bad('no lock at the subject', q.starts)
        s.still(); s.turn(*PLACES[2], 500); s.go(200); s.still(); want = s.nearest(); q.let_go(1500); q.rest(want, 1)

GAPS = 40, 120, 180, 220, 250, 280, 310, 340, 380, 430, 500, 600
def af_s_focus_half(s):
    """A half press before, during and after our focus: his comes first, focuses at the subject and is followed from there."""
    back_button(s); pressed(s, Focusing(s), 'S', GAPS)

def af_s_focus_on(s):
    """The same with AF-ON again."""
    back_button(s); pressed(s, Focusing(s), 'B', GAPS)

def af_s_focus_full(s):
    """The full press before, during and after our focus: a picture each time, with priority on RELEASE or FOCUS. Not within 170 ms after AF-ON: there the original drops it itself."""
    back_button(s); q = Focusing(s)
    for k, gap in enumerate((200, 260, 300, 340, 385, 400, 460, 530, 600)):
        s.c.write(PRIORITY, [k & 1]); q.recompose(k % 2, 'B'); q.let_go(gap); n, t, took = s.count['exposures'], s.c.ms, None; s.buttons('SF')
        while s.c.ms - t < 1500 and s.count['exposures'] == n: s.go(10)
        took = round(s.c.ms - t); s.go(200); s.buttons('S'); s.go(300); s.buttons(''); s.go(2500)
        s.say(f'{gap} ms: ours {q.ours}, the picture after {took} ms, focus at {q.requests}')
        if s.count['exposures'] == n: s.bad('no picture')
        q.rest(); q.round(320, 240, 'S') if s.nearest() != (0, 0) else None

def during(s, things):
    """Our focus is on, and so many ms after its press he does something else. Ours is let go, nothing is left, and the camera goes on: before on_event() playback waited for ever for an answer."""
    back_button(s); q = Focusing(s)
    for k, (name, does, back) in enumerate(things):
        for wait in 5, 60, 110, 160:
            s.go(300); q.recompose(k % 2, 'B'); q.let_go(0)
            while not q.ours and s.c.ms - q.t < 1500: s.go(5)
            s.go(wait); does(s); s.go(1500); s.say(f'{name}, {wait} ms after ours, state', s.c.word(0x1218a70, 'B')); q.rest()
            if not q.ours and q.white: s.say('  the subject was not seen')
            elif [a for a, _ in q.ours] != [2, 1]: s.bad('ours was not pressed and let go')
            back(s); s.go(800); asked = []
            for _ in range(4):
                n = s.count['requests']; s.buttons('S'); s.go(600); asked.append(s.count['requests'] - n); s.buttons(''); s.go(1200)
            s.say('then', asked)
            if not asked[3]: return s.bad('the camera takes no press any more')
            s.look(*s.place()); s.go(100)
            if s.point() != (0, 0): q.round(320, 240)

def key(name, wait=0): return lambda s: (s.c.key(name), s.go(150), s.c.key(name, False), s.go(wait))
def shooting(s): s.c.half_press(); s.go(300); s.c.half_press(False); s.go(3000)
def nothing(s): pass
def af_s_focus_play(s):
    """During our focus: playback and the menu."""
    during(s, (('play', key('play'), shooting), ('menu', key('menu'), shooting)))
def af_s_focus_switch(s):
    """During our focus: the focus switch. Not the drive dial: once it was on movie the emulated camera takes no press, with ours or without."""
    during(s, (('C', lambda s: s.switch('C'), lambda s: s.switch('S')), ('M', lambda s: s.switch('M'), lambda s: s.switch('S'))))
def af_s_focus_keys(s):
    """During our focus: AF-L, the magnified view, the four buttons, DISP."""
    def dial(s): s.c.pin(REAR_DIAL, False); s.go(150); s.c.pin(REAR_DIAL, True)
    def l(s): s.buttons('L'); s.go(500); s.buttons('')
    during(s, (('rear dial', dial, lambda s: s.c.word(MAGNIFIED, 'B') and dial(s)), ('back', key('back'), nothing), ('up', key('up'), shooting), ('left', key('left'), shooting)))

def shown(s, q, what='S', wait=0):
    """At rest both sides have the same point, and the next slow press focuses there."""
    s.go(wait); at = s.point()
    if s.recorded() != at: s.bad(f'the recording side is at {s.recorded()}, the point at {at}')
    q.requests.clear(); s.press(what, subject=False, asks=None); s.say('focus at', q.requests)
    if q.requests[:1] != [at]: s.bad('not at the point that is shown')
    s.buttons(''); s.go(1500)

def af_s_quick_switch(s):
    """Let go after recomposing, and the focus switch turned before the point has moved: to C and to M, and from playback. Nothing of ours is left at the recording side, whichever way the switch goes then."""
    q = Quick(s)
    for mode in 'C', 'M':
        q.recompose(); s.buttons(''); s.go(40); s.switch(mode); s.go(2000)
        if mode == 'C': shown(s, q)
        for m in ('S', 'M', 'S') if mode == 'C' else ('C', 'S'):
            s.switch(m); s.go(1500)
            if s.recorded() != s.point(): s.bad(f'{m}: the recording side is at {s.recorded()}, the point at {s.point()}')
        shown(s, q); shown(s, q); q.round(*PLACES[1]); q.round(320, 240)
    q.recompose(); s.buttons(''); s.go(40); s.c.key('play'); s.go(150); s.c.key('play', False); s.go(1500); s.switch('C'); s.go(1500)
    s.c.half_press(); s.go(300); s.c.half_press(False); s.go(4000)
    for _ in 1, 2: s.buttons('S'); s.go(500); s.buttons(''); s.go(1500)                       # after playback the emulated camera takes no press until the third one
    shown(s, q); s.switch('S'); s.go(1500); shown(s, q)

def af_s_quick_limit(s):
    """The point is already as far out as a large frame can go, and he recomposes further: there is no move, and the next slow presses focus where the frame is. Then a quick press that is recomposed
    back to the old point, ended by AF-L."""
    q = Quick(s); s.c.write(AREA_SIZE, [5, 5]); s.press(); s.turn(610, 60); s.go(200); s.buttons(''); s.go(1500); edge = s.point(); s.say('5 x 5 at', edge, 'recorded', s.recorded())
    if not (0 < edge[0] <= 10 and 0 < edge[1] <= 4): s.bad('too far')
    s.press(); s.turn(620, 50, 500); s.go(200); s.buttons(''); s.go(1500)
    if s.point() != edge: s.bad('the point is at', s.point())
    for _ in 1, 2: shown(s, q)
    s.c.write(AREA_SIZE, [3, 3]); s.press(); s.turn(320, 240); s.go(200); s.buttons(''); s.go(1500); was = s.point()
    q.recompose(); q.after(200); s.turn(320, 240, 500); s.go(200); s.buttons('SL'); s.go(300); s.buttons('L'); s.go(500); s.buttons(''); s.go(1500)
    if s.point() != was: s.bad('the point is at', s.point(), 'and was', was)
    shown(s, q); shown(s, q)

def af_s_switch(s):
    """The focus switch turned during the lock and back; the point moved in S is where C begins."""
    s.press(); s.turn(450, 155); s.switch('C'); s.go(1500); s.buttons(''); s.go(1000)
    s.say('in C: point', s.point(), 'follower', s.running())
    if s.running(): s.bad('the follower goes on')
    s.switch('S'); s.go(1500); s.round(450 if s.point() == (0, 0) else 320, 155 if s.point() == (0, 0) else 240)
    s.round(190, 325); at = s.point()
    s.switch('C'); s.go(1500)
    if s.point() != at or s.recorded() != at: s.bad('the point in C is', s.point(), s.recorded())
    s.look(*s.place()); s.buttons('S'); s.go(800); s.say('AF-C: ours', s.c.word(s.sym['one_box'])); s.buttons(''); s.go(800)
    if s.point() != at: s.bad('AF-C moved the point')
    s.switch('S'); s.go(1500); s.round(450, 155)

def af_s_grid(s):
    """325 points; the subject beyond the outermost point; a large frame, which can't go as far."""
    s.call(0xb51098, 0x34d, 1, 0); s.go(300); s.fine = True
    for at in (433, 170), (212, 301), (320, 240): s.round(*at)
    s.fine = False; s.call(0xb51098, 0x34d, 0, 0); s.go(300)
    for at in (610, 60), (30, 420), (320, 240): s.round(*at)

def af_s_large(s):
    """A large frame can't go as far as a small one: the firmware's own limits, no more."""
    s.press(); s.turn(610, 60); s.go(200); s.c.write(AREA_SIZE, [5, 5]); s.buttons(''); s.go(500)
    s.say('a frame of 5 x 5 at', s.point())
    if not (0 < s.point()[0] <= 10 and 0 < s.point()[1] <= 4) or s.recorded() != s.point(): s.bad('too far', s.recorded())

def af_s_and_c(s):
    """ULTRATRACK in both: S, C, S, C, each with its own tracking. The point as S left it."""
    s.switch('C'); s.go(1500); keys(s, 'menu left down right down right down down down menu back back'); s.go(1500)
    s.say('C: mode', s.c.word(0x119f2bc, 'B'), 'choice', s.c.word(0x119357c, 'B'))
    for at in (450, 155), (190, 325):
        s.switch('S'); s.go(1500); s.say('S: mode', s.c.word(0x119f2bc, 'B'), [s.c.read(a, 1)[0] for a in CHOSEN]); s.round(*at)
        s.switch('C'); s.go(1500); was = s.point(); s.count['moves'] = s.count['events'] = 0
        s.look(*s.place()); s.go(100); s.buttons('S'); s.go(900); s.turn(320, 240); s.go(200); x, y, _ = s.square()
        s.say('C: mode', s.c.word(0x119f2bc, 'B'), 'one box', s.c.read(s.sym['one_box'], 1)[0], 'square', x, y)
        if s.c.read(s.sym['one_box'], 1)[0] != 1 or max(abs(x - 320), abs(y - 240)) > 16: s.bad('no UltraTrack in C')
        s.buttons(''); s.go(1000)
        if s.point() != was or s.count['moves'] or s.count['events'] or s.running(): s.bad('C moved the point')

def af_s_displays(s):
    """Every display that BACK goes through, with and without a frame at rest."""
    for k in range(4):
        keys(s, 'back'); s.go(2500); s.round(*PLACES[k % 3])

def af_s_lost(s):
    """The subject disappears: the point goes where the square last stood."""
    s.press(); s.turn(450, 155); s.go(200)
    s.world = np.stack([clouds(k) for k in (20, 21, 22)], 2); s.look(*s.at); s.go(700)
    x, y, unsure = s.square(); s.say('lost, the square at', x, y, 'white' if unsure else 'green'); s.at = x, y
    s.let_go(s.nearest())

def af_s_movie(s):
    """On the movie screen nothing of ours."""
    s.drive(7); s.press(asks=None); s.turn(450, 155); s.go(200)
    s.say('running', s.running()); s.buttons(''); s.go(800)
    if s.count['follower on'] != s.before['follower on'] or s.count['events'] or s.point() != (0, 0): s.bad('ours runs in a movie')

def af_s_faces(s):
    """Face detection on. No face: as ever. One beside the point: Fuji's focuses on it, so ours stays out and the point stays. The face is made up, as in faces.py: the detector sees none in our pictures."""
    keys(s, 'menu left down right ' + 'down ' * 8 + 'right up menu back back'); s.go(1500); s.say('face detection', s.c.word(0x10cd5e0 + s.c.word(0x10c2fe0) * camera.SETTINGS_LEN + 0xc8, 'B'))
    face = []
    s.stops[0x18db388] = lambda core: s.c.write(0x22ec260, struct.pack(f'<{1 + 3 * len(face)}I', len(face), *[w for f in face for w in f]))
    def used(core):
        s.say('AT THE RESULT', [s.c.word(a) for a in (0x1dae394, 0x1dae708, 0x1daea7c)], s.c.read(0x1be11a1, 1).hex(), s.c.read(s.c.reg(core, 'r0'), 12).hex(), 'kind', s.c.word(KIND, 'B'))
        s.result(core)
    s.stops[RESULT] = used
    s.round(450, 155)
    face[:] = [(4 | 20 << 16, 0x5000, 0x3800)]; s.go(1000)
    s.press(); s.c.screenshot('single-face'); s.turn(190, 325); s.go(200); s.still(None); s.let_go(None)
    if s.count['follower on'] != s.before['follower on'] or s.count['events'] != s.before['events']: s.bad('ours runs with a face')
    face.clear(); s.go(1500); s.round(320, 240)

MAGNIFIED, REAR_DIAL = 0x119f785, (0, 13)
def af_s_kept(s):
    """AF-L has taken the focus over, then playback or the menu before the point has moved, and AF-L let go there: nothing runs, and back in the shooting view the point isn't moved long after."""
    for name in 'play', 'menu':
        was = s.point(); s.press(); s.turn(400, 200, 300); s.buttons('SL'); s.go(300); s.buttons('L'); s.go(60)
        s.c.key(name); s.go(150); s.c.key(name, False); s.go(1500); there = s.point(); s.buttons(''); s.go(1000)
        s.say('in', name, 'follower', s.running(), 'point', s.point())
        if s.running(): s.bad('the follower goes on in', name)
        s.go(4500); s.c.half_press(); s.go(300); s.c.half_press(False); s.go(3500)
        for _ in 1, 2: s.buttons('S'); s.go(500); s.buttons(''); s.go(1500)
        s.say('back', 'follower', s.running(), 'point', s.point())
        if s.running() or s.point() != there: s.bad('moved long after it was let go')
        s.round(*((450, 155) if s.point() != (6, 4) else (190, 325)))

def af_s_magnified(s):
    """The magnified view: during a lock ours stops and the point stays; nothing of ours starts in it. That press is the last: the emulator's live view stands still after it, with Fuji's alone too."""
    def dial():
        s.c.pin(REAR_DIAL, False); s.go(150); s.c.pin(REAR_DIAL, True); s.go(1500); s.say('rear dial: magnified', s.c.word(MAGNIFIED, 'B'), 'follower', s.running())
        return s.c.word(MAGNIFIED, 'B')
    for what in 'S', 'L':                                       # while the half press holds, and AF-L
        s.press(); s.turn(420, 180, 300); s.go(200); s.still()
        if what == 'L': s.buttons('SL'); s.go(300); s.buttons('L'); s.go(300)
        was, there = s.point(), dial()
        if there:
            if s.running(): s.bad('the follower goes on, magnified')
            s.let_go(None)
            if dial(): s.bad('still magnified')
            s.go(1000)
            if s.point() != was: s.bad('the point is moved')
        else: s.let_go(s.nearest())
        s.go(500); s.round(*((190, 325) if what == 'S' else (320, 240)))
    if not dial(): s.bad('not magnified')
    s.press(asks=1, subject=False); s.go(700); s.c.screenshot('single-magnified'); s.let_go(None)
    if s.running() or s.count['follower on'] != s.before['follower on'] or s.count['events'] != s.before['events']: s.bad('ours starts in the magnified view')

SCENES = {name: f for name, f in list(globals().items()) if name.startswith('af_s_')}

def make(scene, build):
    s = Single(build)
    try:
        if scene.startswith('af_s_focus') and s.values <= (3 if scene in ('af_s_focus_return', 'af_s_focus_shown', 'af_s_focus_lost') else 2): s.say('left out of this build: nothing to try')
        else: SCENES[scene](s)
    except Exception as e:
        s.bad('THE EMULATOR STOPS:', type(e).__name__, str(e)[:300])
    return s.end()
