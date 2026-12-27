#!/usr/bin/env python3
"""ULTRATRACK with the AF-L button set to AF-ON in the camera's own menu: does the square follow with the button alone as with a half press? In the emulator's
container, after all/build.sh:

  emulator/python.sh all/af_on.py FRAMES [off] [searching] [wide] [large] [STEPS ...]      FRAMES: folder with 000.bmp ... (60 per second) and true.json; STEPS: see ORDERS
      off: SHUTTER AF for AF-C is OFF, the button alone focuses. searching: the ui never hears that the focus is found. wide: WIDE/TRACKING. large: the AF task
      calls the subject 30 percent large, which it never does here by itself

Each line: what is held during the turn, how often the way of a change was gone, and the square's places. The measurements' results are made up, as in
ultratrack/emulator/square.py; the start is put on the subject. Pictures: work/emu-out/af-on/
"""
import collections, json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('emulator', 'card', 'all', 'ultratrack/sim')]
import turn                                     # before the others: ultratrack/sim/ has one of the same name
import struct
import camera, files, follow, square, watch

AF_L = 6, 4                                     # pin of the button, low when pressed
ORDERS = {'half': ('S',), 'button': ('B',), 'button-half': ('B', 'BS'), 'half-button': ('S', 'BS'), 'half-let-go': ('BS', 'B'), 'button-let-go': ('BS', 'S')}
MOVING, STATUS = 0x24f76e4, 0x10c62b0           # where the ui asks whether the boxes move; pointer to what it takes the state of the focus from (+0xc935)
START_AGAIN, SUBJECT_SIZE = 0x18854c8, 0x1cfb3bc       # frame task: a start takes the point and the size, percent, that the AF task told last
WAY = {'frame handler': 0x17583c4, 'burst handler': 0x1790240, 'moved': 0x17af6f8, 'points': 0x17af570, 'to the ui': 0x1650d80}

def set_af_on(c, show):
    """BACK held: the list of the buttons; AF-L is the eighth, AF-ON two below what it is set to."""
    def key(name, ms=150):
        c.key(name); show(ms); c.key(name, False); show(500)
    key('back', 3000)
    for name in ['down'] * 7 + ['right', 'down', 'down']:
        key(name)
    c.screenshot('af-on/list')
    key('menu'); show(700); c.screenshot('af-on/set'); show(300)
    c.half_press(); show(400); c.half_press(False); show(6000); c.screenshot('af-on/idle-0')        # leaves the list
    for k in 1, 2:                              # BACK also changes what the screen shows
        key('back'); show(4500); c.screenshot(f'af-on/idle-{k}')

def shutter_af_off(c, show):
    """SET UP, BUTTON/DIAL SETTING, SHUTTER AF, AF-C: OFF. From then on a half press only meters in AF-C."""
    def keys(name, times=1, wait=300):
        for _ in range(times):
            c.key(name); show(150); c.key(name, False); show(500 + wait)
    keys('menu', wait=1200); keys('left', wait=800); keys('down', 3); keys('down', wait=800); keys('right', wait=1000)
    keys('down', 3); keys('right', wait=1200)
    keys('down', 9); keys('right', wait=1000)
    keys('down'); keys('right', wait=1000)
    keys('down'); keys('menu', wait=1200)
    c.screenshot('af-on/shutter-af')
    c.half_press(); show(400); c.half_press(False); show(3000)

def main(folder, *steps):
    off, searching, wide, large = (w in steps for w in ('off', 'searching', 'wide', 'large'))
    steps = [w for w in steps if w in ORDERS] or ORDERS
    camera.Camera.area_mode = watch.choose_tracking
    os.makedirs(os.path.join(ROOT, 'work', 'emu-out', 'af-on'), exist_ok=True)
    with open(os.path.join(folder, 'true.json')) as o:
        true = json.load(o)
    frames, sym = follow.pictures(folder), files.symbols('follower')
    f = turn.FromCard(true)
    c, boxes, way = f.c, [], collections.Counter()
    def drawn(core):
        h, w, y, x = struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))
        boxes.append((round(c.ms - start), x + w // 2, y + h // 2, w))
    shared = lambda k: c.word(sym['shared'] + 4 * k)            # pressed, rescanned, missed, sure, active, choice
    stops = {square.RESULT: lambda core: square.fill(c, core, shared(4) and shared(2)), square.DRAWN: drawn}
    stops |= {a: lambda core, n=n: way.update([n]) for n, a in WAY.items()}
    if searching:
        stops[MOVING] = lambda core: c.write(c.word(STATUS) + 0xc935, [1])
    if large:
        def tell_size(core):
            c.write(SUBJECT_SIZE, [30]); way.update(['large'])
        stops[START_AGAIN] = tell_size
    show = lambda ms: f.show(frames[:1], ms)
    for name in ('up', 'menu') if wide else ('up', 'down', 'menu'):                           # ULTRATRACK below WIDE/TRACKING
        c.key(name); show(150); c.key(name, False); show(900)
    show(600)
    set_af_on(c, show)
    if off:
        shutter_af_off(c, show)
    def hold(what):
        c.pin(AF_L, 'B' not in what)
        c.half_press('S' in what)
    hold('B'); show(700); hold(''); show(2500)          # the first press after the menus only brings the screen back
    for name in steps:
        first, *then = ORDERS[name]
        start, n = c.ms, len(f.log)
        del boxes[:]; way.clear()
        hold(first); f.show(frames[:1], 700, extra=stops)
        c.screenshot(f'af-on/{name}-0')
        before, begun = len(boxes), shared(0)
        hold(then[0] if then else first)
        f.show(frames, len(frames) / .06, extra=stops)
        f.show(frames, 500, at=len(frames) - 1, extra=stops)
        c.screenshot(f'af-on/{name}-1')
        word, moved = c.word(sym['square_side']), [b[1:3] for b in boxes[before:]]
        done = [e for e in f.log[n:] if 'done' in e]
        places = [p for i, p in enumerate(moved) if not i or p != moved[i - 1]]
        print(f'{name:13} starts of the follower {sum(e["message"][0] for e in f.log[n:])}, pictures {len(done)}, one new press {shared(0) == begun}; ours {shared(4)} one box {c.read(sym["one_box"], 1)[0]}; {dict(way)}; '
              f'drawn {before} + {len(moved)}, places {len(places)}: {places[:3]} .. {places[-2:]}; UltraTrack {[round(v) for v in watch.place((word >> 10 & 2047) / 2, (word >> 21) / 2, 720, 480)]}, '
              f'subject {[round(v) for v in watch.place(*true[-1], 720, 480)]}; working picture {c.word(0x1c759dc)} wide; {c.b.failure() or "no failure"}', flush=True)
        hold(''); f.show(frames[:1], 900, extra=stops)

if __name__ == '__main__':
    main(*sys.argv[1:])
