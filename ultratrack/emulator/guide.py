#!/usr/bin/env python3
"""What a user does with the camera, in the whole emulated one: several presses in a row, at the side and in the middle, between them a full press, a burst and the AF MODE list.
Before every build that goes to a camera: ultratrack/emulator/guide.sh. One scene alone:

  emulator/python.sh ultratrack/emulator/guide.py SCENE BUILD      BUILD: the word given to all/build.sh, or a folder with a /, or stock: Fuji's firmware alone, which says whether the emulator can do the scene

Wrong is: the camera stands still, a press without a new start, request, scan or result, one that is not in focus at the end or is at the distance of the press before (the subject
is somewhere else at each press), a request long after letting go, a full press without a picture, a follower that tells nothing. What is made up: ours_short_search.py.
"""
import os, struct, sys
import numpy as np
scene, build = sys.argv[1:3]
if scene.startswith('af_s_'):                                    # UltraTrack in AF-S: single.py, a camera of its own
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import single
    made = single.make(scene, build); build = os.path.basename(build).removeprefix('all-')
    print(*made[0], sep='\n')
    print(f'{build} {scene}: {"WRONG " + str(len(made[1])) if made[1] else "good"}, {made[2]} presses', made[3])
    sys.exit(bool(made[1]))
sys.argv = [sys.argv[0], 'found', 'locked' if build == 'stock' else build]
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'emulator')]
import ours_short_search as o
build = os.path.basename(build).removeprefix('all-')
IMAGE, EXPOSURE, HANDLER = 0x187f7d8, 0xc3c340, (0x57b00, 0x57d00)      # a live view image; the sensor's readout is started
WHERE = [o.units(v) for v in (3000, 3400, 2700, 3300, 2600, 3100, 2800)]                # the subject, press by press; a depth of field is 40
STOCK = build == 'stock'

class Guide(o.Run):
    exposes = True
    def __init__(s):
        super().__init__(stock=STOCK)
        s.quiet, s.wrong, s.count, s.presses, s.steps = True, [], dict.fromkeys(('images', 'requests', 'without a scan', 'pictures'), 0), 0, []
        def add(at, name, before=None):
            def f(core):
                s.count[name] += 1
                if before: before(core)
            s.stops[at] = f
        add(IMAGE, 'images'); add(0x175a10c, 'requests', s.request); add(o.TAKEN, 'pictures')
        old = s.stops[0x18ae184]
        def record(core):
            old(core)
            s.count['without a scan'] += s.records[-1][1] > 6 and not s.c.word(o.SCAN)
        s.stops[0x18ae184] = record

    def say(s, *text):
        s.steps.append(f'{s.c.ms - s.zero:7.0f} ' + ' '.join(map(str, text)) + f' | lens {round(s.lens.now())}')
    def bad(s, *text):
        s.say(f'WRONG: press {s.presses}:', *text); s.wrong.append(s.steps[-1])
    def go(s, ms):
        """False once the camera stands still."""
        for _ in range(max(1, round(ms / 50))):
            s.run(min(ms, 50))
            for core in (0, 1):
                if HANDLER[0] <= s.c.reg(core, 'pc') < HANDLER[1]:
                    s.bad(f'THE CAMERA STANDS STILL, core {core}')
                    raise SystemExit
    def down(s, column=None, where=None):
        if column is not None:
            s.start_at(column)
        s.where = where or WHERE[s.presses % len(WHERE)]
        s.pick = s.where - 10                                   # in the middle the sensor stage finds it
        s.presses += 1
        s.was = dict(s.count), s.shared('told_count'), s.shared('pressed'), len(s.results), len(s.records)
        s.say(f'PRESS {s.presses}, subject at {s.where}, column {(10 * s.at[0] - 288) // 448}')
        s.c.half_press()
    def up(s, gap, check=True):
        """Lets go; after `gap` ms the next press may come."""
        count, told, pressed, results, records = s.was
        new = s.results[results:]
        s.say('LET GO:', {k: v - count[k] for k, v in s.count.items()}, f'records {len(s.records) - records}, results {len(new)}, told {s.shared("told_count") - told}, last result {new[-1:]}')
        if check:
            if s.count['requests'] == count['requests'] or not new: s.bad('no request or no result in this press')
            else:
                if not any(b == 0 and abs(to - s.where) <= 2 * o.DEPTH for _, _, b, to in new[-3:]): s.bad('not in focus on the subject')
                if not STOCK:
                    if s.shared('pressed') == pressed: s.bad('no new press for the follower')
                    if not s.shared('active') or s.shared('followed') != s.shared('pressed'): s.bad('the follower did not start')
                    if s.shared('told_count') - told < 3: s.bad('the follower tells nothing')
        s.c.half_press(False)
        s.go(min(gap, 250))
        n = s.count['requests']
        if gap > 250:
            s.go(gap - 250)
            if s.count['requests'] > n: s.bad('requests go on after letting go')
    def press(s, ms, gap, column=None, where=None):
        s.down(column, where); s.go(ms); s.up(gap)
    def full(s, ms):
        s.taken = 0
        def exposed(core): s.taken += 1
        s.stops[EXPOSURE] = exposed
        s.say('FULL PRESS'); s.c.pin(o.camera.S2, False); s.go(ms); s.c.pin(o.camera.S2, True)
        s.say(f'full press let go: {s.taken} exposures')
        del s.stops[EXPOSURE]
        if not s.taken: s.bad('no picture')

def presses(s, column):
    for gap in 300, 500, 1000, 2000, 300:
        s.press(1000, gap, column)
def side_0(s): presses(s, 0)
def side_1(s): presses(s, 1)
def side_11(s): presses(s, 11)
def side_12(s): presses(s, 12)
def middle(s): presses(s, 6)

def in_a_scan(s):
    """Let go while the lens scans, pressed again after 20 to 300 ms."""
    for wait, gap in (60, 20), (120, 50), (200, 100), (450, 20), (700, 300):
        s.down(11); s.go(wait); s.up(gap, check=False)
    s.press(1500, 500)

def sides(s):
    """From the middle to the side while pressed, so that the distance is held there; then presses at the side and in the middle with the subject somewhere else."""
    for column in 11, 1:
        s.down(6); s.go(900); s.start_at(column); s.say('TO THE SIDE'); s.go(1500)
        s.say('held', s.shared('held') != 0); s.up(300)
        s.press(1200, 500, column); s.press(1000, 400, 6)

def after_full(s):
    """The dial stays where the emulator starts (0x22); at position 0 (0x1d) it can't develop the picture."""
    for column in 11, 6:
        s.down(column); s.go(1000); s.full(400); s.go(1200); s.up(1500, check=False)
        s.press(1200, 500, column); s.press(1000, 500, column)

def after_burst(s):
    s.drive(6)
    for column in 11, 6:
        s.down(column); s.go(1000); s.full(800); s.go(1200); s.up(1500, check=False)
        s.press(1200, 500, column); s.press(1000, 500, column)

def long(s):
    s.press(10000, 1000, 11); s.press(1000, 500, 1)

def lists(s):
    """The AF MODE list between the presses."""
    def keys(names):
        for n in names.split():
            s.c.key(n); s.go(150); s.c.key(n, False); s.go(700)
    for k, column in enumerate((11, 11, 1, 6)):
        s.press(1000, 500, column)
        keys('menu right'); s.c.screenshot(f'guide-{build}-list-{k + 1}')
        s.say('the list')
        keys('menu menu menu'); s.go(300)

# Fuji's back button focus: a button set to AF-ON, and what the half press does in AF-C. The settings are made in the camera's own menus, before the lens is made up.
AF_L = 6, 4                                                      # pin of the button, low when pressed
BOXES, FRAME = 0x24f88b4, 0x24f81bc              # the ui draws boxes, r0 = 20: those that move with the subject; the still frame of the start point
def buttons(shutter_af, shutter_ae):
    def settings(c, choose=o.watch.choose_tracking):
        def keys(names):                                        # 'down*3': three times, 'left/1300': waits longer after it
            for w in names.split():
                name, _, wait = w.partition('/'); name, _, times = name.partition('*')
                for _ in range(int(times or 1)):
                    c.key(name); c.run(150); c.key(name, False); c.run(int(wait or 600))
        choose(c)
        c.key('back'); c.run(3000); c.key('back', False); c.run(500)                               # held: the list of the buttons, as all/af_on.py
        keys('down*7 right down*2 menu/1200')
        c.half_press(); c.run(400); c.half_press(False); c.run(6000); keys('back/3000 back/3000')
        if not shutter_af:
            off = 'right/1500 down right/1500 down menu/1700 '
            keys('menu/1700 left/1300 down*3 down/1300 right/1500 down*3 right/1700 down*9 ' + off + ('' if shutter_ae else 'left/1300 down/1100 ' + off))
            c.half_press(); c.run(400); c.half_press(False); c.run(3000)
        stored = [c.word(0x119287c + k, 'B') for k in (0x6a, 0x698, 0x69a)]                        # AF-L is AF-ON; SHUTTER AF and SHUTTER AE, AF-C, are off
        assert stored == [7, not shutter_af, not shutter_ae], stored
        c.pin(AF_L, False); c.run(700); c.pin(AF_L, True); c.run(2500)                             # the first press after the menus only brings the screen back
    def scene(f):
        f.before = settings
        return f
    return scene

def hold(s, what, ms, want, column=None, near=2, frame=True):
    """What is held from now on: B AF-ON, S half press, F full press. want: 'new', a new tracking, from the start point and in focus; 'on', the one before goes on; '', nothing is
    focused any more: the still frame of the start point as with nothing pressed. near: depths of field; frame=False: the ui need not have drawn it yet."""
    def boxes(core):
        if s.c.reg(core, 'r0') == 20:
            word = 0 if STOCK else s.c.word(s.sym['square_side'])
            s.drawn.append((s.c.ms, (word >> 10 & 2047) / 2 if word >> 10 and s.c.read(s.sym['one_box'], 1)[0] == 1 else None))
        else: s.drawn.append((s.c.ms, 'frame'))
    def still(core):
        if s.c.reg(core, 'r0') != 20: s.drawn.append((s.c.ms, 'frame'))
    def own(core): s.c.write(o.CHOICE, [0])                     # as in ours_short_search.py, but before the first drawing
    s.stops |= {BOXES: boxes, FRAME: still, 0x1885260 if STOCK else 0x1885258: own}
    if column is not None:
        s.start_at(column); s.where = s.pick = WHERE[s.presses % len(WHERE)]
        s.presses += 1; s.begun = s.at[0]
    s.say('HOLD', what or 'nothing', want and f'({want})')
    if 'F' in what: s.taken, s.stops[EXPOSURE] = 0, lambda core: setattr(s, 'taken', s.taken + 1)
    s.drawn, pressed, then = [], s.shared('pressed'), s.c.ms
    s.c.pin(AF_L, 'B' not in what); s.c.half_press('S' in what); s.c.pin(o.camera.S2, 'F' not in what)
    if not want:                                                # the measurement in work ends, and the ui draws once more
        s.go(150)
        ms -= 150
    told, results = s.shared('told_count'), len(s.results)
    s.go(ms)
    new, told = s.results[results:], s.shared('told_count') - told
    drawn = [x for at, x in s.drawn if x != 'frame' and (want or at > then + 150)]
    last = s.drawn[-1:] and s.drawn[-1][1]
    s.say(f'results {len(new)}, told {told}, drawn {len(s.drawn)}, of these boxes {len(drawn)}, last {last}')
    if 'F' in what and not s.taken: s.bad('no picture')
    if not want:
        if drawn: s.bad(f'a box of the tracking that is over is drawn {len(drawn)} times')
        if frame and last != 'frame' and s.presses: s.bad('no frame at the start point')
        if told: s.bad('the follower goes on')
        return
    if not any(b == 0 and abs(to - s.where) <= near * o.DEPTH for _, _, b, to in new[-3:]): s.bad('not in focus on the subject')
    if not drawn and 'F' not in what: s.bad('no box')           # a burst shows no live view, so the follower gets no pictures
    if STOCK: return
    if (s.shared('pressed') != pressed) != (want == 'new'): s.bad('a new press' if want == 'on' else 'no new press')
    if told < 3 and 'F' not in what: s.bad('the follower tells nothing')
    away = [round(x) if x else 'no place' for x in drawn if x is None or abs(x - s.begun) > 40]
    if away: s.bad(f'a box of the press before: {len(away)} times, x {away[0]}, the start point {s.begun}')

# With nothing but the exposure locked the emulator stopped for good after some 0.4 s, until its lens got an iris (ultratrack/docs/study/point-press.md): so the short times here
@buttons(False, True)
def on_first(s):
    """AF-ON, half press added, AF-ON let go; AF-ON again in the same half press, let go again."""
    hold(s, 'B', 900, 'new', 6); hold(s, 'BS', 400, 'on'); hold(s, 'S', 300, ''); hold(s, 'BS', 900, 'new', 8); hold(s, 'S', 1000, '')
@buttons(False, False)
def on_first_no_ae(s): on_first(s)
@buttons(False, True)
def half_first(s):
    """Half press, AF-ON added, half press let go: the tracking goes on. The other order after it."""
    hold(s, 'S', 300, ''); hold(s, 'BS', 1500, 'new', 6); hold(s, 'B', 600, 'on'); hold(s, 'BS', 400, 'on'); hold(s, '', 600, ''); hold(s, 'B', 900, 'new', 8); hold(s, '', 600, '')
@buttons(False, False)
def half_first_no_ae(s): half_first(s)
@buttons(False, True)
def on_picture(s):
    """A picture with AF-ON let go and the half press still held."""
    hold(s, 'B', 900, 'new', 6); hold(s, 'BS', 400, 'on'); hold(s, 'S', 200, ''); hold(s, 'SF', 700, ''); hold(s, '', 600, '')
@buttons(False, True)
def both_picture(s):
    hold(s, 'B', 900, 'new', 8); hold(s, 'BS', 300, 'on'); hold(s, 'BSF', 600, 'on'); hold(s, 'BS', 500, 'on'); hold(s, 'B', 500, 'on'); hold(s, '', 600, '')
@buttons(False, True)
def on_burst(s):
    """The same with a burst, AF-C PRIORITY: RELEASE."""
    s.priority = 0; s.drive(6); on_picture(s)
@buttons(False, True)
def both_burst(s):
    s.priority = 0; s.drive(6); both_picture(s)
@buttons(True, True)
def both_focus(s):
    """SHUTTER AF on: whichever of the two is let go first, the other one still asks for the focus."""
    for first in 'BS':
        hold(s, first, 900, 'new', 6 if first == 'B' else 8); hold(s, 'BS', 500, 'on'); hold(s, 'B', 500, 'on'); hold(s, 'BS', 500, 'on'); hold(s, 'S', 500, 'on'); hold(s, '', 600, '')
def to_side(s):
    hold(s, 'B', 900, 'new', 6); s.start_at(11); s.say('TO THE SIDE'); s.go(1200); hold(s, 'BS', 400, 'on')
    if not STOCK and not s.shared('held'): s.bad('the distance is not held at the side')
@buttons(False, True)
def side_again(s):
    """With the distance held at the side AF-ON is let go in the half press and pressed again on something else, 10 depths of field away; the made-up scan finds it to about 4."""
    to_side(s); hold(s, 'S', 300, ''); hold(s, 'BS', 1800, 'new', 11, near=5); hold(s, 'S', 600, '')
@buttons(False, True)
def side_picture(s):
    to_side(s); hold(s, 'S', 200, ''); hold(s, 'SF', 700, ''); hold(s, '', 600, '')
def next_press(s):
    """The start point is somewhere else at each press: no box where the last one ended."""
    for column in 6, 8, 4, 6:
        hold(s, 'S', 900, 'new', column); hold(s, '', 500, '', frame=False)

# Going nearer fast. Only here does the picture change: a square with detail that becomes larger before a background that stays; the made-up readings and the lens's place
# for it go with it.
def clouds(seed, n=512):
    """Detail of every size, 40 to 220."""
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None]); f[0, 0] = 1
    a = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(n, n))) / f ** 1.1)
    return np.clip(130 + 45 * (a - a.mean()) / a.std(), 40, 220)
def picture(size, x, y=213, half=45, w=640, h=426):
    """BMP; half: of the square at the press, pixels; x, y: its middle."""
    if not PLANES: PLANES.extend(clouds(k) for k in range(6))
    v, u = np.mgrid[0:h, 0:w]
    p, q = (u - x) / size, (v - y) / size
    on = np.maximum(abs(p), abs(q)) < half
    i, j = (p * 2.2).astype(int) % 512, (q * 2.2).astype(int) % 512
    grey, back = PLANES[0][j, i], .6 * PLANES[1][v % 512, u % 512] + 20
    rgb = np.stack([np.where(on, grey + (PLANES[k][j, i] - 130) / 4, back) for k in (2, 3, 4)], 2)
    pixels = np.clip(rgb, 0, 255).astype(np.uint8)[::-1, :, ::-1].tobytes()            # rows of 1920 bytes: no filling
    return b'BM' + struct.pack('<IIIIiiHHIIiiII', 54 + len(pixels), 0, 54, 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0) + pixels
PLANES = []

def nearer(s, side=False, then=None, column=6, sizes=(1., 3.)):
    """The button is held on a subject that becomes three times as large in 1.5 s, or as large as `sizes` say, one after the other; side: it goes to column 11 after that, where its distance is held. then: what is done when it is near.
    column 11: it is at the side from the press on, where there are only the camera's slow scans: in focus some time after it stands."""
    def show(z, x=None):
        x = middle if x is None else x
        s.at, s.where = (round(x), s.at[1]), round(o.units(500) + (start - o.units(500)) * z)       # as far from infinity as it is large
        s.pick = s.where - 10
        s.c.b.set_scene_picture(bmp=picture(z, x))
    def green(when):
        word = s.c.word(s.sym['square_side']) if not STOCK else 0
        seen.append((s.shared('sure'), 2 * (word & 255)))
        if not STOCK and not s.shared('sure'): white.append(when)
    s.start_at(column); s.at = (320 if column == 6 else 521), s.at[1]
    middle = s.at[0]
    start = WHERE[0]
    show(sizes[0]); s.go(600)
    seen, white = [], []
    s.down(); start = round(o.units(500) + (s.where - o.units(500)) / sizes[0]); s.go(1200); green('at the press'); s.say('at the press: sure, side', seen[-1])
    asked = s.count['requests'], len(s.results)
    for a, b in zip(sizes, sizes[1:]):
        if a != sizes[0]: s.go(500)
        for k in range(1, 46):                                      # as somebody who walks: the distance changes evenly
            show(1 / (1 / a + (1 / b - 1 / a) * k / 45)); s.go(33); green(f'on its way to {b:.0f}, {k}')
            if k % 9 == 0:
                now = s.count['requests'], len(s.results)
                s.say(f'{s.c.word(s.sym["shared"] + 4 * SIZE) / 4096 if not STOCK else 0:.2f} times as large, sure and side', seen[-1], 'requests', now[0] - asked[0], 'results', now[1] - asked[1])
                if column == 6 and (now[0] == asked[0] or now[1] == asked[1]): s.bad('the requests stop on its way')
                asked = now
    s.go(1000 if column == 6 else 4000); green('at the end')
    s.say('at the end: sure, side', seen[-1])
    if side:
        for k in range(1, 31):
            show(3., 320 + (521 - 320) * k / 30); s.go(33); green(f'on its way to the side, {k}')
        s.go(1500); green('at the side')
        s.say('at the side: sure, side', seen[-1], 'held', s.shared('held') != 0)
        if not STOCK and not s.shared('held'): s.bad('the distance is not held at the side')
    if not STOCK:
        if white: s.bad(f'not green {len(white)} times:', white[0])
        larger = sizes[-1] / sizes[0]
        if not .8 * larger * seen[0][1] <= seen[-1][1] <= max(1.2 * larger * seen[0][1], 24): s.bad(f'the square has {seen[-1][1]} pixels, {seen[0][1]} at the press')
    if len(sizes) > 2 or sizes[1] < sizes[0]:
        if abs(s.lens.now() - s.where) > 100: s.bad(f'the lens is at {s.lens.now():.0f}, the subject at {s.where}')
    if then: return then(show)
    s.up(1000)
def grows(s): nearer(s)
def shrinks(s): nearer(s, sizes=(3., 1.))
def there_and_back(s): nearer(s, sizes=(1., 3., 1.))
def grows_side(s): nearer(s, True)
def grows_at_side(s): nearer(s, column=11)
def grows_picture(s):
    """A picture when it is near, with the button held; the tracking goes on after it."""
    def then(show):
        s.full(400); s.go(1500)
        if not STOCK and not s.shared('sure'): s.bad('not green after the picture')
        s.up(1000, check=False); s.press(1200, 500)
    nearer(s, then=then)
def grows_again(s):
    """Near, let go, and pressed again at once on the same subject far away, three walks in a row: the size is that of the new press."""
    def then(show):
        s.up(300); show(1.); s.go(100)
    for _ in range(3): nearer(s, then=then)
SIZE = 8 + 64 + 1 + 96 + 5                                       # word of struct shared: the subject's size, 1/4096

def colours(s):
    """The colour of the box each time the ui draws ours (long file only): how often it changes while it is up, and how short each colour was seen. Returns the function that tells it."""
    import files
    at = None if STOCK else files.symbols('square').get('hook_frame') and files.symbols('square')['hook_square']
    if not at:
        return lambda: None
    drawn, shot = [], set()                                     # (ms, colour); colours that have their picture
    def seen(core):
        if s.c.reg(core, 'r0') != 0 and s.c.read(s.sym['one_box'], 1)[0] == 1:
            word = s.c.word(s.sym['square_side'])
            drawn.append((s.c.ms, 'white' if word >> 8 & 1 else 'orange' if word >> 9 & 1 else 'green'))
            if len(drawn) > 6 and len({c for _, c in drawn[-6:]}) == 1 and drawn[-1][1] not in shot:     # on the screen by now
                shot.add(drawn[-1][1])
                s.c.screenshot(f'colour-afc-{drawn[-1][1]}')
    s.stops[at] = seen
    def tell():
        runs, total = [], {}                                    # [colour, from, to, whether it ended in another one], a box up without a gap
        for ms, colour in drawn:
            total[colour] = total.get(colour, 0) + 1
            if runs and ms - runs[-1][2] < 300:
                if runs[-1][0] == colour:
                    runs[-1][2] = ms
                    continue
                runs[-1][2], runs[-1][3] = ms, True
            runs.append([colour, ms, ms, False])
        shortest = {}
        for colour, a, b, changed in runs:
            if changed:
                shortest[colour] = min(shortest.get(colour, 1e9), b - a)
        s.say('COLOUR RUNS (colour, at, ms)', [(c, round(a - s.zero), round(b - a)) for c, a, b, _ in runs])
        s.say(f'COLOURS drawn {total}, {sum(r[3] for r in runs)} changes, shortest before a change in ms {({k: round(v) for k, v in shortest.items()})}')
    return tell

if __name__ == '__main__':
    o.watch.choose_tracking = getattr(globals()[scene], 'before', o.watch.choose_tracking)
    s = Guide()
    s.zero = s.c.ms
    tell = colours(s)
    try:
        globals()[scene](s)
    except SystemExit:
        pass
    except Exception as e:
        s.bad('THE EMULATOR STOPS:', str(e)[:300])
    if s.c.b.failure() not in (None, 'null'): s.bad('failure', str(s.c.b.failure())[:200])
    tell()
    print(*s.steps, sep='\n')
    print(f'{build} {scene}: {"WRONG " + str(len(s.wrong)) if s.wrong else "good"}, {s.presses} presses', s.count)
    sys.exit(bool(s.wrong))
