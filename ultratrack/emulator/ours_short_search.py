#!/usr/bin/env python3
"""The short contrast search in the whole firmware with ours in it, started from the memory card's file. First all/build.sh.

  emulator/python.sh ultratrack/emulator/ours_short_search.py WHAT [BUILD] [long]      WHAT: a function at the end of this file; BUILD: the word given to all/build.sh; long: more lines

What the emulator doesn't have is made up here: a lens with contrast (lens.py), readings of phase detection (in the middle every point reads the subject's distance, at the
side none has one), the follower's place (the square's column) and that it is sure. The lens's data have no phase detection:
the original's reason 3 against it is made a yes, every other one stays. The ask is written into the shared words by the debugger, as the follower would.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
long = 'long' in sys.argv
what, build = [a for a in sys.argv[1:] if a != 'long'] + [''] * (len(sys.argv) < 3 + long)
if build:
    os.environ['ALL_BUILT'] = os.path.join(HERE, '..', '..', build if '/' in build else 'work/all-' + build)       # with a /: that folder
sys.argv = sys.argv[:1]
sys.path[:0] = [os.path.join(HERE, '..', '..', d) for d in ('all', 'menu', 'card', 'emulator')]
import camera, chart, files, try_card, watch
from lens import DEPTH, FASTEST, INFINITY, Lens, units

RECORDS, INDEX, RECORD = 0x1b569b4, 0x1b569aa, 0x159c
PLAN, SCAN, STATUS, PRIORITY, CHOICE, REASON = 0x1b31870, 0x1c27840, 0x10c7600, 0x10c8900, 0x119357c, 0x1be11a1
MAY_CALLED = 0x176a4b8, 0x176ba08, 0x176ed14, 0x1770448          # behind the calls of "may it use phase detection?"
MEASURE, MEASURED = 0x17517b8, 0x1751d38                         # phase detection's request: about to expose the sensor; the readings are there
RELEASE, TAKEN = 0x14ef7b4, 0xd33264                            # the shutter's own check, only at the press; the capture says that one of a burst is taken
SLEEP = 0x4de9c                                                  # of the operating system, ms
DRIVE = 0x37c0                                                   # room/survey.py: voltages of the drive dial, 0 to 6
EVALUATION = 0x1771f9c                                          # after a second exposure in the same request: about to have it evaluated, by hardware the emulator lacks
DECISION = 0x1751d3c                                             # what is made of the sensor stage's pick is clear
MODE, DECIDED, QUALITY = 0x1d02f68, 0x1d0332c, 0x1d150c0       # kind of the record; what was made of it; of the pick, which is behind it
LENS_WAS, TRIES = 0x1d0346e, 0x1d02fac                           # at the measurement; measurements in this request
STOPPING = 0x1cfb1b8                                             # live view is about to stop: no image goes to the follower
SIDE, MIDDLE = (108, 240), (320, 240)                            # columns 1 or 2, and 6
FOLLOWED = 0x118bbe8                                             # the follower's point, column and row
SUBJECT, CLOSE = units(3000), units(10)                           # CLOSE: so far off a pick may be
SHARED = ['pressed', 'rescanned', 'missed', 'sure', 'active', 'choice', 'followed', 'told_count'] + ['told'] * 64 + ['read_count'] + ['read'] * 96 + ['held', 'searched', 'asked', 'asked_count', 'clock', 'size', 'changed']         # the last one only in builds with STRAIGHT

class Run:
    def __init__(s, priority=1, stock=False):
        """stock: the camera's own start with Fuji's firmware alone; what the follower would say is a word of its own then."""
        s.priority, s.stock = priority, {'active': 1} if stock else None
        s.start = None if stock else try_card.Start(files.read('ffboot.bin'))
        c = s.c = camera.Camera() if stock else s.start.c
        c.b.set_scene_picture(bmp=chart.picture())
        (c if stock else s.start).run(16500)
        if not stock:
            print(*s.start.log[-2:], sep='\n')
        c.write(CHOICE, [0]); c.write(PRIORITY, [priority])       # ULTRATRACK; FOCUS
        watch.choose_tracking(c)
        s.at, s.where, s.behind, s.phase, s.zero, s.quiet, s.lost = MIDDLE, SUBJECT, None, True, c.ms, not long, False
        s.unsure = False
        s.sym, s.records, s.plans, s.results = {} if stock else files.symbols('follower'), [], [], []
        s.lens = Lens(c, SUBJECT, contrast=s.contrast)
        c.write(c.word(camera.CONFIGURATION) + 0x1a0000 + 0x15a6, struct.pack('<H', units(1000)))       # lens.py: it can't go slowly
        s.stops = {0x18ae184: s.record, 0x17aee18: s.window, 0x17aed0c: s.placed, 0x17b72f4: s.plan, 0x176bbcc: s.scan, 0x1769a44: s.result, 0x175a10c: s.request, 0x1639d2c: s.may_go, 0x14e1e9c: lambda core: s.say('THE PICTURE IS ASKED FOR')}
        s.stops |= {a: s.may for a in MAY_CALLED}
        s.stops[0x18936b8] = lambda core: c.write(CHOICE, [0])   # a press: ULTRATRACK. choose_tracking() has left WIDE/TRACKING in the menu
        s.stops |= {MEASURE: s.measure, EVALUATION: s.measure, DECISION: s.decided}
        s.pick, s.way = SUBJECT - 25 * DEPTH, []                       # what the sensor stage finds by itself: the background

    contrast_of = None
    def contrast(s, x):
        if s.contrast_of:
            return s.contrast_of(x)
        k = 1 / (1 + ((x - s.where) / (8 * DEPTH)) ** 2) if s.where is not None else 0
        return .1 + .9 * k

    def say(s, *text):
        print(f'{s.c.ms - s.zero:7.0f}', *text, f'| lens {round(s.lens.now())}', flush=True)

    def shared(s, name, value=None):
        if s.stock is not None:
            return s.stock.get(name, 0)
        at = s.sym['shared'] + 4 * SHARED.index(name)
        return s.c.word(at) if value is None else s.c.write(at, struct.pack('<I', value))

    def ask(s, way, depths=0):
        """depths: how far the subject has moved by its size, larger is nearer; 0: it doesn't say (and a build without STRAIGHT is not told)."""
        press = s.shared('pressed')
        at = s.sym['shared']
        if depths and min(a for a in s.sym.values() if a & ~1 > at) - at >= 4 * len(SHARED):          # that build has the word
            s.shared('changed', round(depths * DEPTH * 512 / 3 / (round(s.lens.now()) - INFINITY)) & 0xffffffff)
        s.shared('asked', press if way > 0 else press ^ 1)
        s.shared('asked_count', s.shared('asked_count') + 1)
        s.say('ASKED', 'nearer' if way > 0 else 'farther')

    # ---- what is made up ----
    def may(s, core):
        why = s.c.word(REASON, 'B')
        yes = why == 3 and s.phase and s.shared('active')        # the first request by contrast: the follower starts with it
        if yes:
            s.c.write(REASON, [0]); s.lens.set(core, 0, 0)
        s.say('may it use phase detection?', 'yes' if yes else f'no, reason {why}', hex(s.c.reg(core, 'pc') - 4)) if not s.quiet else None

    exposes = False
    def measure(s, core):
        """The sensor stage's readings are made up. exposes: a request of kind 0 has its own exposure all the same, so that live view starts again after it, and with it the follower."""
        if s.exposes and s.c.reg(core, 'pc') == MEASURE and s.c.word(MODE, 'B') == 0:
            return
        s.picked()
        s.lens.set(core, 0, 30); s.lens.set(core, 14, MEASURED); s.lens.jump(core, SLEEP)

    def start_at(s, column, row=3):
        """The point where the press begins, as chosen by hand, and the made-up square there. At the side the original itself refuses phase detection (reason 1)."""
        for k in (0, 1):
            s.c.write(camera.SETTINGS + k * camera.SETTINGS_LEN + 4, struct.pack('<II', column, row))
        s.at = round(28.8 + 44.8 * column), round(83.2 + 44.8 * row)

    def drive(s, position):
        low, high = sorted(struct.unpack('<HH', s.c.read(s.c.word(camera.CONFIGURATION) + DRIVE + 4 * position, 4)))
        if s.priority:                                            # the dial sets it anew from the camera's own setting, so that has to be FOCUS too: the keys of focus_priority.py
            for name in ['menu'] + ['down'] * 13 + ['right', 'down', 'right', 'down', 'menu', 'back', 'back', 'back']:
                s.c.key(name); s.c.run(150); s.c.key(name, False); s.c.run(700)
        s.c.b.xpp_adc_input('adc', 1, (low + high) // 2)
        s.run(2500)
        s.say('drive', hex(s.c.word(0x119f25c, 'B')), 'priority', s.c.word(PRIORITY, 'B'))
        assert s.c.word(PRIORITY, 'B') == s.priority

    def picked(s):
        """What the sensor stage writes for a record of kind 0 before it tells the AF task (0x17706a0, 0x1770040): where the lens is, and its pick."""
        if s.c.word(MODE, 'B') == 0:
            lens = round(s.lens.now())
            s.c.write(LENS_WAS, struct.pack('<hB', lens, 1)); s.c.write(TRIES, [s.c.word(TRIES, 'B') + 1])
            s.c.write(QUALITY - 6, struct.pack('<h', lens)); s.c.write(QUALITY, struct.pack('<Ih', *((2, lens) if s.pick is None else (0, s.pick))))

    def decided(s, core):
        w = s.c.word
        if w(MODE, 'B') == 0:
            s.say(f'kind 0 decided {w(DECIDED, "B")} (1 in focus, 3 not, 0 again, 4 contrast), quality {w(QUALITY)} pick {w(QUALITY + 4, "h")}, lens was {w(QUALITY - 6, "h")}, '
                  f'goes to {w(0x1d02fa2, "h")}, tries {w(0x1d02fac, "B")}, limits {w(0x1d02f9a, "h")} to {w(0x1d02f98, "h")}, eyes {w(0x1d034e4, "B")}')

    def window(s, core):
        if not s.quiet: s.say('the window is asked for')
        x, y = s.at
        s.c.write(s.c.reg(core, 'r6'), struct.pack('<2i', (10 * x - 288) // 448, (10 * y - 832) // 448))

    def placed(s, core):
        """A request by contrast begins: it copies the follower's point (0xd2e29c) and lays its window around it (0x180d768)."""
        x, y = s.at
        s.c.write(FOLLOWED, struct.pack('<2i', (10 * x - 288) // 448, (10 * y - 832) // 448))

    def record(s, core):
        c, n = s.c, s.c.word(INDEX, 'H')
        r = RECORDS + RECORD * (n % 100)
        kind = c.word(r + 4, 'B')
        told, times = s.shared('told_count'), [round(c.word(r + 0x38)) << 1] * 64
        if s.stock is None:
            at = s.sym['shared'] + 4 * SHARED.index('told')
            times = list(struct.unpack('<64I', c.read(at, 256)))
            c.write(at, struct.pack('<64I', *(t and (t | 1) - (s.lost or s.unsure) for t in times)))
        c.write(r + 0xa8, struct.pack('<HHIB', *s.at, times[(told - 1) % 64] >> 1, s.lost))
        if kind < 7:
            c.write(r + 0xb8, struct.pack('<I', c.word(r + 0x38)))
            c.write(r + 0x3c, struct.pack('<h', round(s.lens.now())))
            for k in range(25):
                here = 3 <= (10 * s.at[0] - 288) // 448 <= 9     # the columns with phase detection
                c.write(r + 0xc4 + 0x68 * k, struct.pack('<BBh', 0 if here else 2, 0, s.where if here else 0))
        s.records.append((c.ms - s.zero, kind))
        s.now = r
        if not s.quiet:
            s.say(f'record of kind {kind}, time {c.word(r + 0xb8)}, made {c.word(r + 0x38)}, follower {times[(told - 1) % 64] >> 1}, count {told}, active {s.shared("active")}, depth {c.word(r + 0x30, "H")}, lens {c.word(r + 0x3c, "h")}')

    # ---- what is seen ----
    def plan(s, core):
        P, S = PLAN, s.c.word(SCAN)
        s16 = lambda a: s.c.word(a, 'h')
        s.plans.append((s.c.ms - s.zero, s.c.word(P + 1, 'B'), s16(P + 8), s16(P + 0xa), s16(P + 0xe)))
        s.say(f'plan: kind {s.c.word(P + 1, "B")} from {s16(P + 8)} to {s16(P + 0xa)} step {s16(P + 0xe)} speed {s.c.word(P + 0x10)}'
              + (f'; result {s.c.word(S + 0x8c, "B")} inside {s.c.word(S + 0x160, "B")} peak {s16(S + 0x8e)}' if s.c.word(P + 1, 'B') == 3 else ''))

    def scan(s, core): pass

    def result(s, core):
        b = s.c.read(s.c.reg(core, 'r0'), 8)
        if not s.records:
            return s.say('result without a record: let go before there was one')
        r, by = s.now, s.records[-1][1]
        s.results.append((s.c.ms - s.zero, by, b[2], s.c.word(r + 0x1572, 'h')))
        if by < 7:                                               # the original sends the lens there itself, in steps the emulator has no sensor for
            s.lens.move(s.results[-1][3], FASTEST, 0, 'sent by phase detection')
            s.lens.due = None                                    # nobody waits for it
        s.say(f'result of kind {by}: {"in focus" if b[2] == 0 else "not in focus"}, shown {b[3]}, at {struct.unpack_from("<h", b, 4)[0]}; to {s.c.word(r + 0x1572, "h")}; held {s.shared("held") != 0} '
              f'searched {s.shared("searched")} of {s.shared("asked_count")}')

    def request(s, core):
        if not s.quiet:
            s.say('request of kind', s.c.word(0x1d20c84 + 0x2c * s.c.word(0x1b1d78c, 'B'), 'B'), 'burst', s.c.word(0x118bb4c, 'B'))

    def may_go(s, core):
        if not s.quiet:
            s.say('may a waiting picture go? status', s.c.word(STATUS, 'B'))

    def run(s, ms):
        s.lens.run(ms, s.stops)

    def until_plan(s):
        n = len(s.plans)
        while len(s.plans) == n:
            s.run(2)

    def end(s):
        if 0x57b00 <= s.c.reg(0, 'pc') < 0x57d00:                # the firmware's handler for a wrong address, a loop without end
            s.say('THE CAMERA STANDS STILL')
        for t, name, v in s.lens.log:
            print(f'{t - s.zero:7.0f} lens: {name} {v}')
        print('failure', str(s.c.b.failure())[:300], 'words', {k: hex(s.shared(k)) for k in ('pressed', 'active', 'followed', 'told_count', 'held', 'searched', 'asked', 'asked_count')})

def held(s, ms=500):
    """AF-ON held, in focus in the middle, then the square at the side."""
    s.zero = s.c.ms
    s.c.half_press()
    s.run(700)
    s.at = SIDE; s.say('TO THE SIDE')
    s.run(ms)
    s.lens.log.clear()

def found(s, by=5 * DEPTH, ms=700):
    """The subject has come nearer: the lens goes there and stays, and phase detection is back."""
    held(s); s.where = SUBJECT + by; s.ask(1 if by > 0 else -1); s.run(ms)

def wall(s, back=6 * DEPTH, share=.7):
    """The subject has not moved, and most of the window is what is behind it. Asked to go farther (as the first version could) nothing may happen; asked wrongly to go
    nearer the lens comes back. Then the subject does come nearer."""
    held(s)
    one = lambda x, at: 1 / (1 + ((x - at) / (3.5 * DEPTH)) ** 2)
    s.contrast_of = lambda x: .1 + .9 * ((1 - share) * one(x, s.where) + share * one(x, SUBJECT - back))
    s.ask(-1); s.run(500)
    s.ask(1); s.run(3100)
    s.where = SUBJECT + 5 * DEPTH; s.ask(1); s.run(600)

def nothing(s):
    """No peak on that way: back to where it was. Then a second ask, too early."""
    held(s); s.where = SUBJECT - 5 * DEPTH; s.ask(1); s.run(700)
    s.ask(1); s.run(300)

def none(s):
    """No contrast at all."""
    held(s); s.where = None; s.ask(1); s.run(700)

def released(s):
    """Let go in the middle of the search, then a new press with the subject in the middle."""
    held(s); s.where = SUBJECT + 5 * DEPTH; s.ask(1)
    s.until_plan(); s.run(30)
    s.say('LET GO'); s.c.half_press(False); s.run(400)
    s.at = MIDDLE; s.say('PRESSED AGAIN, IN THE MIDDLE'); s.c.half_press(); s.run(700)

def full_press(s):
    """The shutter pressed fully in the middle of the search, priority FOCUS."""
    held(s); s.where = SUBJECT + 5 * DEPTH; s.ask(1)
    s.until_plan(); s.run(30)
    s.say('FULL PRESS'); s.c.pin(camera.S2, False); s.run(1200)

def full_press_held(s):
    """The same press without a search, to compare with, and where the lens goes."""
    burst(s, None)

def burst(s, dial=6, at=SIDE, background=SUBJECT - 25 * DEPTH, before=120):
    """A quick burst with the subject held at the side; what the sensor stage picks for the request between the pictures (kind 9) is the background. Where the lens goes,
    also at the pictures themselves."""
    if dial is not None:
        s.drive(dial)
    held(s)
    if at != SIDE:
        s.at = at; s.say('BACK IN THE MIDDLE'); s.run(300)
    s.pick = background
    s.run(before); s.lens.log.clear()
    s.stops[RELEASE] = lambda core: s.say('may the picture be taken? status', s.c.word(STATUS, 'B'))
    s.stops[TAKEN] = lambda core: s.say('A PICTURE OF THE BURST, status', s.c.word(STATUS, 'B'))
    s.say('FULL PRESS'); s.c.pin(camera.S2, False)
    for _ in range(100):
        s.run(10); s.way.append((s.c.ms - s.zero, round(s.lens.now())))
    s.c.pin(camera.S2, True); s.run(300)
    steps = [s.way[0]] + [b for a, b in zip(s.way, s.way[1:]) if a[1] != b[1]]
    print('the lens in the burst:', *(f'{t:.0f}:{x}' for t, x in steps))

def long_burst(s, dial, ms=3000, after=4000, sure=True, back=800, at=SIDE):
    """AF-ON held on (here: half press) before, through and after a long burst; the times without any result of the follower are given.
    After the measurement of a request of kind 9 the emulator's live view stays "stopping" (STOPPING, set by 0x1876f74; a start clears it, and none comes, in the middle neither), so
    no image gets to the follower any more until a contrast scan begins. back: so many ms after such a measurement the debugger clears it, as a start would; None: never.
    sure: what the follower is from then on."""
    s.drive(dial)
    held(s)
    if at != SIDE:
        s.at = at; s.say('BACK IN THE MIDDLE'); s.run(300)
    s.run(120); s.lens.log.clear(); s.plans.clear()
    s.stops[TAKEN] = lambda core: s.say('A PICTURE OF THE BURST, status', s.c.word(STATUS, 'B'))
    told, heard, s.flag = s.shared('told_count'), s.c.ms, 0
    s.due = None
    def decided(core):
        s.decided(core)
        if s.c.word(MODE, 'B') == 0 and back is not None:
            s.due = s.c.ms + back
    s.stops[DECISION] = decided
    def watch(ms):
        nonlocal told, heard
        for _ in range(ms // 10):
            s.run(10); s.way.append((s.c.ms - s.zero, round(s.lens.now())))
            if s.due and s.c.ms > s.due:
                s.due = None
                s.c.write(STOPPING, [0]); s.unsure = not sure; s.say('LIVE VIEW IS BACK')
            now, flag = s.shared('told_count'), s.c.word(0x118bb4c, 'B')
            if flag != s.flag:
                s.flag = flag; s.say('burst flag', flag)
            if now != told:
                if s.c.ms - heard > 150:
                    s.say(f'THE FOLLOWER TELLS AGAIN, after {s.c.ms - heard:.0f} ms')
                told, heard = now, s.c.ms
    for at, name in {0x1774304: 'LIVE VIEW BETWEEN PICTURES STARTS', 0x17744b4: 'IT STOPS', 0x187f410: 'live view starts', 0x1874bec: 'live view stops for the follower'}.items():
        s.stops[at] = lambda core, name=name: s.say(name)
    frames = {}
    def frame(core):
        t = int(s.c.ms - s.zero) // 100
        frames[t] = frames.get(t, 0) + 1
    s.stops[0x187f7d8] = frame                                  # an image of the live view is there
    s.say('FULL PRESS'); s.c.pin(camera.S2, False)
    watch(ms)
    s.say(f'FULL PRESS LET GO, nothing told for {s.c.ms - heard:.0f} ms')
    s.c.pin(camera.S2, True)
    watch(after)
    s.say(f'END, nothing told for {s.c.ms - heard:.0f} ms')
    steps = [s.way[0]] + [b for a, b in zip(s.way, s.way[1:]) if a[1] != b[1]]
    print('live view images in each 0.1 s:', *(f'{t * 100}:{n}' for t, n in frames.items()))
    print('the lens in the burst and after it:', *(f'{t:.0f}:{x}' for t, x in steps))

def long_4(s): long_burst(s, 4)
def long_6(s): long_burst(s, 6)
def long_4_middle(s): s.pick = SUBJECT - CLOSE; long_burst(s, 4, at=MIDDLE)
def long_6_middle(s): s.pick = SUBJECT - CLOSE; long_burst(s, 6, at=MIDDLE)
def long_4_never(s): long_burst(s, 4, back=None)
def long_6_never(s): long_burst(s, 6, back=None)
def long_4_unsure(s): long_burst(s, 4, sure=False)
def long_6_unsure(s): long_burst(s, 6, sure=False)

def burst_3(s):
    burst(s, 3)

def burst_middle(s):
    """The same in the middle: the original goes by its own pick."""
    burst(s, at=MIDDLE)

def burst_middle_3(s):
    burst(s, 3, MIDDLE)

def burst_near(s):
    """In the middle with a pick so near to the lens that the original is content with it."""
    burst(s, at=MIDDLE, background=SUBJECT - CLOSE)

def burst_slow(s):
    burst(s, 4)

def burst_slow_middle(s):
    burst(s, 4, MIDDLE)

def burst_slow_bad(s):
    """In the middle, where the original goes by its own, with every result of a picture in the burst made "not in focus": are the pictures taken?"""
    def bad(core):
        if s.c.word(MODE, 'B') == 2:
            s.c.write(s.c.reg(core, 'r0') + 2, [2, 2])
        s.result(core)
    s.stops[0x1769a44] = bad
    burst(s, 4, MIDDLE)

def from_side(s):
    """AF-ON at the side from the first moment, held for 4 s. After three scans with the same result the original's requests scan no more, SCAN is 0 then: code that read it without asking would stop here."""
    s.zero, s.at = s.c.ms, SIDE
    s.c.half_press(); s.run(4000)

def between_scans(s):
    """Phase detection is not allowed any more after a search; later the follower asks in the few ms between the start of a request that does not scan and its record. The next one doesn't
    scan either, and is taken for the search: earlier builds stopped here."""
    held(s); s.ask(1)
    while not any(by > 6 for _, by, *_ in s.results): s.run(1)
    s.phase, record, last, asked = False, s.stops[0x18ae184], [0], []
    def ask(core):
        record(core)
        if s.records[-1][1] > 6 and not s.c.word(SCAN):
            if s.c.ms - s.zero > 4300 and s.c.ms - last[0] > 200 and not asked:
                asked.append(s.ask(1))
            last[0] = s.c.ms
    s.stops[0x18ae184] = ask
    s.run(7000)

def burst_nothing(s):
    """The sensor stage has no pick."""
    burst(s, background=None)

def dark(s):
    """Phase detection is not allowed any more once the search has begun: the lens stays, no scan of the whole range; then the subject is lost, and that ends."""
    held(s); s.where = SUBJECT + 5 * DEPTH; s.ask(1)
    s.until_plan(); s.phase = False; s.run(1500)
    s.lost = True; s.say('LOST'); s.run(2000)

if __name__ == '__main__':
    s = Run()
    try:
        globals()[what](s)
    except Exception as e:
        s.say('THE EMULATOR STOPS:', str(e)[:300])
    s.end()
