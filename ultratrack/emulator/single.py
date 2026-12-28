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

AF_L, STEP = (6, 4), 22.4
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
    """AF-L takes the lock over from the half press, twice; the point moves only when it is let go too. Then AF-L alone: nothing of ours."""
    for at in PLACES[:2]:
        s.press(); s.turn(400, 200, 500); s.buttons('SL'); s.go(300); s.buttons('L'); s.go(300); s.turn(*at); s.go(200); s.still(); s.let_go(s.nearest())
    s.press('L', asks=0); s.turn(320, 240); s.go(200); s.still(None); s.let_go(None)
    s.round(320, 240)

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
    """AF-L has taken the lock over, then playback or the menu, and AF-L let go there: the follower stops there, and back in the shooting view the point isn't moved long after."""
    for name in 'play', 'menu':
        was = s.point(); s.press(); s.turn(400, 200, 300); s.buttons('SL'); s.go(300); s.buttons('L'); s.go(500)
        if not s.running(): s.bad('AF-L did not take over')
        s.c.key(name); s.go(150); s.c.key(name, False); s.go(1500); s.buttons(''); s.go(1000)
        s.say('in', name, 'follower', s.running(), 'point', s.point())
        if s.running(): s.bad('the follower goes on in', name)
        s.go(4500); s.c.half_press(); s.go(300); s.c.half_press(False); s.go(3500)
        for _ in 1, 2: s.buttons('S'); s.go(500); s.buttons(''); s.go(1500)
        s.say('back', 'follower', s.running(), 'point', s.point())
        if s.running() or s.point() != was: s.bad('moved long after it was let go')
        s.round(*((450, 155) if name == 'play' else (190, 325)))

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
        SCENES[scene](s)
    except Exception as e:
        s.bad('THE EMULATOR STOPS:', type(e).__name__, str(e)[:300])
    return s.end()
