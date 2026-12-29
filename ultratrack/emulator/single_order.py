#!/usr/bin/env python3
"""What he does before, during and after a half press of ours (AF-S ON RELEASE = MOVE + FOCUS): nothing lost, doubled or out of order, nothing held afterwards, a picture for each full press, and the
camera still takes a press.

  emulator/python.sh ultratrack/emulator/single_order.py BUILD WHAT [MS after ours ...]     WHAT: a name in THINGS, or off, off_full, red, meter; with :0 behind it AF-S ON RELEASE is at MOVE POINT, to compare
  emulator/python.sh ultratrack/emulator/single_order.py BUILD strokes[:0][,fn2] MS/STROKES ...     what he presses, to the ms: b40bsf200b1200 is AF-ON, 40 ms later a full press with it, 200 ms later AF-ON
                    alone, 1200 ms later nothing; d is a click of a dial, dsf one and the full press at once. All of them in one start of the camera. With fn2 AF-ON is on Fn2, not on the AF-L button
"""
import sys, os, re
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'store')]
import camera
from single import *

RECEIVED, BEGINS, EVENT, HOW = 0x14da7e0, 0x15299f8, 0x120d8a0, 0x120d8a8
KEPT = 0x1217d00                                # 2: the menus' event is a press that they kept themselves and begin with once more
ASKED = 0x1cf9cd0
MADE = 0x2012                                   # AF-ON: the menus make it themselves of the event of the button that has it
BEFORE, WAITS = 200, (None, 5, 30, 60, 90, 110, 130, 160, 220, 400)         # None: so long after letting go, before ours

class Order:
    """The keys as the menus' task takes them from its mailbox, and as it begins with them, behind our hook."""
    def __init__(o, s):
        o.s, o.came, o.begun, o.others = s, [], [], []
        def log(into):
            def seen(core):
                c = s.c; e, v, how = c.word(EVENT), c.word(EVENT + 4), c.word(HOW, 'H')
                if into is o.came and e < 0x6000: e, how = e & ~0xc00, e & 0xc00
                if into is o.begun and c.word(KEPT, 'B') == 2: return
                if e and e < 0x8000 and e != MADE and not (e == 0x33 and v) and v != 0x110 and not (e in (7, 8) and v == 0x100 and not how): into.append((round(c.ms), e, v, how))        # not the shutter's own repetition, nor what the menus make up themselves
                elif into is o.begun and e not in (0, 0x8033, 0x33): o.others.append((round(c.ms), hex(e), hex(v)))
            return seen
        s.stops |= {RECEIVED: log(o.came), BEGINS: log(o.begun)}
    def clear(o): o.came.clear(); o.begun.clear(); o.others.clear()
    def check(o):
        if [x[1:] for x in o.came] != [x[1:] for x in o.begun]:
            o.s.bad('the keys came', *(f'{t - o.s.zero:.0f}:{e:x}/{v:x}/{h:x}' for t, e, v, h in o.came), 'and went on', *(f'{t - o.s.zero:.0f}:{e:x}/{v:x}/{h:x}' for t, e, v, h in o.begun))
        return len(o.came), max([y[0] - x[0] for x, y in zip(o.came, o.begun)], default=0)

TRACE = 'trace' in sys.argv and not sys.argv.remove('trace')

def tap(*names):
    def does(s):
        for n in names: s.c.key(n); s.go(60); s.c.key(n, False); s.go(60)
    return does
def full(s): s.buttons('SF'); s.go(120); s.buttons('S'); s.go(20); s.buttons('')
def burst(s): s.buttons('SF'); s.go(900); s.buttons('S'); s.go(50); s.buttons('')
def taps(s):
    for _ in range(4): s.buttons('S'); s.go(60); s.buttons(''); s.go(60)
def on_taps(s):
    for _ in range(3): s.buttons('B'); s.go(60); s.buttons(''); s.go(60)
def full_then_play(s): full(s); s.go(30); tap('play')(s)
def spin_then_full(s):
    for k in range(10): s.call(SEND_EVENT, 0x24 + k % 2, 0); s.go(8)         # the dial's clicks, as the task of the keys sends them
    full(s)
def spin(s):
    for k in range(30): s.call(SEND_EVENT, 0x24, 0); s.go(8)
def dial(channel, *values):
    def does(s):
        for v in values: s.c.b.xpp_adc_input('adc', channel, v); s.go(80)
    return does
def on_and_off(does, back, ms=600): return lambda s: (does(s), s.go(ms), back(s))
def focus_switch(s): s.switch('M'); s.go(80); s.switch('C'); s.go(80); s.switch('S')
def back_and_full(s): s.c.key('back'); s.go(60); s.c.key('back', False); s.go(30); full(s)
def dial_to_ch(s): s.c.b.xpp_adc_input('adc', 1, 390)
def dial_to_s(s): s.c.b.xpp_adc_input('adc', 1, 600)
def timer(s): keys(s, 'menu left down down right down right down menu'); s.c.screenshot('order-timer'); keys(s, 'menu'); s.go(1000); s.c.half_press(); s.go(300); s.c.half_press(False); s.go(2500)

# what, how often the sensor is read (twice for a picture, with ours or without; the self-timer's come 2 s after the press), made ready once
THINGS = dict(
    play=(tap('play'), 0, None), play_twice=(tap('play', 'play'), 0, None), menu=(tap('menu'), 0, None), menu_keys=(tap('menu', 'down', 'down', 'back'), 0, None), full=(full, 2, None), taps=(taps, 0, None), on_taps=(on_taps, 0, None), full_then_play=(full_then_play, 2, None),
    burst=(burst, 'more', lambda s: s.drive(6)), timer=(full, 2, timer), spin=(spin, 0, None), spin_then_full=(spin_then_full, 2, None), back_and_full=(back_and_full, 2, None),
    shutter_dial=(dial(5, 230, 505, 230, 1010), 0, None), iso_dial=(dial(6, 300, 700, 1010), 0, None), ev_dial=(dial(7, 300, 700, 555), 0, None), metering=(dial(2, 300, 700, 300, 700), 0, None),
    drive_dial=(on_and_off(dial_to_ch, dial_to_s), 0, None), focus_switch=(focus_switch, 0, None))

def one(s, q, o, k, wait, after=None):
    """Recompose with AF-ON, let go, and wait for ours."""
    s.go(300); q.recompose(k % 2, 'B'); q.let_go(0); o.clear()
    if wait is None: s.go(BEFORE if after is None else after)
    else:
        while not q.ours and s.c.ms - q.t < 1500: s.go(5)
        s.go(wait)

def things(s, what, waits):
    what, _, value = what.partition(':'); does, pictures, ready = THINGS[what]
    back_button(s); ready and ready(s); q, o, read = Focusing(s, int(value or 2)), Order(s), []
    s.stops[0xc3c340] = lambda core: (s.count.update(['exposures']), read.append(round(s.c.ms)))
    for k, wait in enumerate(waits):
        one(s, q, o, k, wait); n, t = s.count['exposures'], round(s.c.ms); read.clear(); was = len(q.ours)
        does(s); s.go(4500 if what == 'timer' else 2500); n = s.count['exposures'] - n; many, late = o.check()
        s.say(f'{what}, {"before ours" if wait is None else f"{wait} ms after ours"} ({was}): {many} keys, at most {late} ms late, sensor read after {[x - t for x in read]}, ours {q.ours}, screen {s.c.word(0x22e75ec, "H"):#x}, list {s.c.word(0x11802c0):#x}')
        if TRACE: s.say('begun', [(a - t, *map(hex, b)) for a, *b in o.begun], 'and', [(a - t, *b) for a, *b in o.others][:160]); s.c.screenshot(f'order-{what}-{wait}')
        if n != pictures and (pictures != 'more' or n < 4): s.bad(f'the sensor is read {n} times, not {pictures}')
        q.rest(); asked = []
        for _ in range(7):              # out of playback, which takes the original some 5 s until the lens is there again, or the menu, and then a focus
            n = s.count['requests']; s.buttons('S'); s.go(700); asked.append(s.count['requests'] - n); s.buttons(''); s.go(1800)
            if asked[-1]: break
        o.check()
        if not asked[-1]: return s.bad('the camera takes no press any more', asked, 'state', s.c.read(0x1218a70, 4).hex(), 'screen', hex(s.c.word(0x22e75ec, 'H')), 'came', o.came, 'begun', o.begun, o.others[:30])
        s.look(*s.place()); s.go(100)
        if s.point() != (0, 0): q.round(320, 240)

def fn2_button(s):
    """AF-ON on Fn2, by the camera's own list; the AF-L button stays as it is."""
    keys(s, 'back', 500); s.c.key('back'); s.go(3000); s.c.key('back', False); s.go(500); keys(s, 'down right'); keys(s, 'down ' * 24 + 'up ' * 5, 300); s.c.screenshot('order-fn2'); keys(s, 'menu')
    s.go(1000); s.c.half_press(); s.go(400); s.c.half_press(False); s.go(6000)
    s.buttons = lambda what: (s.c.pin((2, 4), 'B' not in what), s.c.half_press('S' in what), s.c.pin(camera.S2, 'F' not in what))

def strokes(s, what, cases):
    """Prints each: a picture for each full press, or LOST. MOVE POINT at the same moments tells whether the original loses it too."""
    what, *more = what.split(','); value = int(what.partition(':')[2] or 2); lost = 0
    (fn2_button if 'fn2' in more else back_button)(s); q, o, read = Focusing(s, value), Order(s), []
    s.stops[0xc3c340] = lambda core: read.append(round(s.c.ms))
    for k, case in enumerate(cases):
        wait, _, pressed = case.partition('/'); after = int(wait[1:]) if wait[0] == 'a' else BEFORE; wait = None if wait[0] in 'ab' else int(wait)
        if value: one(s, q, o, k, wait, after)
        else: s.go(300); q.recompose(k % 2, 'B'); q.let_go(after if wait is None else 390 + wait); o.clear()      # ours begins about that long after letting go
        home, want = s.point(), s.nearest(); q.requests.clear(); read.clear(); before, t, was, wanted = list(q.ours), round(s.c.ms), '', 0
        for down, ms in re.findall(r'([a-z]*)(\d*)', pressed):
            for _ in range(down.count('d')): s.call(SEND_EVENT, 0x24 + k % 2, 0)
            if down != 'd': down = down.strip('dx'); s.buttons(down.upper()); wanted += 'f' in down and 'f' not in was; was = down
            s.go(int(ms or 0))
        s.buttons(''); s.go(3500); many, late = o.check(); held = [s.c.read(a, 1)[0] for a in (0x1193f76, 0x121ac55, 0x121ac56)] + [s.c.word(0x1cf9b48, 'B')]; missing = wanted - len(read) // 2; lost += missing > 0
        s.say(f'{what} {case}: ours {before}, sensor read after {[x - t for x in read]}, {many} keys, at most {late} ms late, focus at {q.requests}, recorded {s.recorded()}', 'LOST' if missing > 0 else 'TOO MANY' if missing < 0 else '')
        print('so far', s.steps[-1], flush=True)
        if TRACE: s.say('begun', [(a - t, *map(hex, b)) for a, *b in o.begun], 'and', [(a - t, *b) for a, *b in o.others][:160])
        if held != [0, 1, 1, 0]: s.bad('something is held', held)
        if value == 4:              # FOCUS + RETURN: his first press focuses at the subject, or with AF-ON at his own point, and that is where it is after a picture
            first = re.sub(r'[^a-z]|[dx]', '', pressed)[:1]
            if [x for x in q.requests if x][-1:] != [home if first == 'b' or wanted > 1 or not (q.ours or 'a' in case) else want] or s.point() != home or 'f' in pressed and s.recorded() != home: s.bad(f'the subject was at {want}, his point {home}, focus at {q.requests}, the point is {s.point()}, recorded {s.recorded()}')
        s.buttons('S'); s.go(400); s.buttons(''); s.go(5000); s.look(*s.place()); s.go(100)
        if s.point() != (0, 0): q.round(320, 240)
    s.say(f'TOTAL {what}: {lost} of {len(cases)} lost')

def off(s, what, waits):
    """The power switch. One start of the camera for each; 'none': ours is not on (AF-S ON RELEASE at MOVE POINT)."""
    import kept
    wait = waits[0]; back_button(s); q, o = Focusing(s, 0 if wait == 'none' else 2), Order(s)
    if wait == 'none': s.go(300); q.recompose(0, 'B'); q.let_go(300); o.clear()
    else: one(s, q, o, 0, wait)
    if 'full' in what: s.buttons('SF')
    t = s.c.ms; kept.switch(s.c, False)
    if 'full' in what: s.go(200); s.buttons('')
    s.go(6000); many, late = o.check(); power = [(a, b) for a, b in zip([x for x in o.came if x[1] == 6], [x for x in o.begun if x[1] == 6])]
    s.say(f'{what}, {wait}: ours {q.ours}; the switch was seen after', [round(a[0] - t) for a, _ in power], 'ms and went on', [b[0] - a[0] for a, b in power], 'ms later; then', [(a - round(t), *b) for a, *b in o.others][-8:],
          'state', s.c.read(0x1218a70, 4).hex(), 'flash', s.count['flash'], 'screen', hex(s.c.word(0x22e75ec, 'H')))
    if not power: s.bad('not switched off')

def fails(s, core): s.count['results'] += 1; s.c.write(s.c.reg(core, 'r0'), bytes((0, 0, 2, 2)))

def red(s, what, waits):
    """Ours finds nothing: red until a second after it was let go, and gone as soon as he does something."""
    back_button(s); q = Focusing(s); tick = s.sym['single_tick'] & ~1; seen = []
    import files; hook = files.symbols('square')['hook_frame']; s.stops[hook] = lambda core: seen.append(round(s.c.ms))
    for k, then in enumerate(('nothing', 'half', 'play')):
        s.go(300); q.recompose(k % 2, 'B'); s.stops[RESULT] = lambda core: fails(s, core); q.let_go(0)
        while not q.ours and s.c.ms - q.t < 1500: s.go(5)
        s.go(150); seen.clear(); t = s.c.ms; s.c.screenshot(f'order-red-{then}-1'); s.stops[RESULT] = s.result
        if then == 'half': s.buttons('S')
        if then == 'play': s.c.key('play'); s.go(60); s.c.key('play', False)
        s.go(600); s.c.screenshot(f'order-red-{then}-2'); s.buttons(''); s.go(900); s.c.screenshot(f'order-red-{then}-3'); s.say(then, 'ours', q.ours, 'the frame was drawn at', [x - round(t) for x in seen])
        s.go(1500); s.c.half_press(); s.go(300); s.c.half_press(False); s.go(6500); s.look(*s.place()); s.go(100)
        if s.point() != (0, 0): q.round(320, 240)

def meter(s, what, waits):
    """SHUTTER AF off, by the camera's menu. AF-ON finds nothing, and a half press after it, which only meters, says nothing of a focus: the frame is as it is."""
    back_button(s); shutter_af = 0x119287c + 0x690; was = s.c.read(shutter_af, 16)
    keys(s, 'menu', 1700); keys(s, 'left', 1300); keys(s, 'down down down down'); keys(s, 'down', 1300); keys(s, 'right', 1500); keys(s, 'down down down'); keys(s, 'right', 1700); keys(s, 'down ' * 9); keys(s, 'right', 1500)
    s.c.screenshot('order-meter-menu'); keys(s, 'right', 1500); keys(s, 'down', 1200); keys(s, 'menu', 1700); s.say('SHUTTER AF', was.hex(), 'is', s.c.read(shutter_af, 16).hex())
    s.c.half_press(); s.go(400); s.c.half_press(False); s.go(3000); s.stops[RESULT] = lambda core: fails(s, core)
    def asked(core):                    # with OFF the emulated camera asks for the same in AF-S as with ON (ultratrack/docs/ultratrack-af-s.md): the parts are made those of AF-C, where OFF leaves the focus out
        by, at = s.c.word(ASKED + 1, 'B'), s.c.reg(core, 'r1') + 8; s.say('asked by', by, 'parts', hex(s.c.word(at)))
        if by == 0: s.c.write(at, struct.pack('<I', s.c.word(at) & ~0xc))
    s.stops[s.sym['on_send'] & ~1] = asked
    words = lambda: f'word {s.c.word(0x22e7b78):#x}, status {s.c.word(0x10c7601, "B")}, half {s.c.word(0x1193f76, "B")}, {s.count["requests"]} requests, {s.count["metering only"]} metering only'
    for k in 1, 2:
        s.buttons('B'); s.go(900); s.say('AF-ON fails:', words()); s.c.screenshot(f'order-meter-{k}-on'); s.buttons(''); s.go(1200)
        s.buttons('S')
        for t in 80, 300, 900: s.go(t); s.say('half press:', words()); s.c.screenshot(f'order-meter-{k}-half-{t}')
        s.buttons(''); s.go(1200)

if __name__ == '__main__':
    build, what, *waits = sys.argv[1:]
    s = Single(build); waits = waits if what.startswith('strokes') else [None if w == 'before' else w if w == 'none' else int(w) for w in waits] or WAITS
    try: (strokes if what.startswith('strokes') else off if what.startswith('off') else dict(red=red, meter=meter).get(what, things))(s, what, waits)
    except Exception as e: s.bad('THE EMULATOR STOPS:', type(e).__name__, str(e)[:200])
    steps, wrong, *_ = s.end()
    skip = ('PRESS', 'subject at', 'LET GO', '  ours', 'called 0x')
    print(*(x for x in steps if not any(w in x for w in skip) or 'WRONG' in x), sep='\n'); print('WRONG' if wrong else 'ok', build, what, len(wrong))
