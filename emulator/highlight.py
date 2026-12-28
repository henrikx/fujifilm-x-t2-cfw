#!/usr/bin/env python3
"""The highlight warning (mods/highlight/, docs/highlight-warning.md) in the whole emulated camera, started from the card. After MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh:

  ALL_BUILT=work/all-highlight-zebra-log-long emulator/python.sh emulator/highlight.py S|C|MOVIE|MENU [delay]

The emulated unit counts nothing. So a made-up one puts numbers into each result just before the firmware hands it over: a scene that trembles from result to result, with full points in some
zones, counted by the limit that stands in the register, taken `delay` results late (1; 2 as a second case). What the white balance then gets is compared with what the same unit gives with
the camera's own limit. MENU: the alert is switched on and off by hand in the camera's menu. Every line has to be good, else the script ends with 1. Pictures: work/emu-out/highlight-CASE-*.png"""
import os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASE, DELAY = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1; sys.argv = [sys.argv[0], 'nothing']          # try_all.py runs what it is told
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu', 'card', 'emulator')]
import camera, try_all, files
READY, MODE, COPY, ITS_RESULT = 0x1836ee0, 0x1d6fa6c, 0x184d094, 0x1df404c
WRITES, HANDLER, READING, ALERT, RANGE, LIVE, OPEN = 0xc40178, 0x16058e8, 0x1c21ac4, 0x119f7d0, 0x1dadf1d, 0x1d6fa6e, 0x1180b20
IDLE = 0x24, 0x26
t = try_all.FromCard(); c, sym = t.c, files.symbols('mod-highlight'); t.name = 'highlight-' + CASE
bad, n, line, own_numbers, read, limits, results = 0, 0, [], {}, [], [], []
full, darker, rest = {}, 45, 400                        # {(colour, zone): points}, stops/100 that live view is darker than the raw file; the light of all other points
def check(what, good):
    global bad
    bad += not good; print('  ', what, '' if good else 'WRONG', flush=True)
def made(limit, points, n):
    """Sums and counts, 64 words for each colour. A point is at `rest` and a little, or full."""
    sums, counts = [], []
    for colour, part in enumerate((8, 20, 8)):
        for z in range(64):
            whole = points * part // 36; top = min(full.get((colour, z), 0), whole); low = whole - top; value = rest + (n * 7 + z) % 16
            sums.append((low * value if limit >= value else 0) + (top * 4095 if limit >= 4095 else 0)); counts.append((low if limit >= value else 0) + (top if limit >= 4095 else 0))
    return struct.pack('<384I', *sums, *counts)
def setting(core): c.write(c.reg(core, 'r0') + 0x41, bytes([dr]))                                 # DYNAMIC RANGE, as the firmware takes it over from its settings: 1, 2, 3
def ready(core):
    global n
    status, at, own = (c.reg(core, f'r{k}') for k in range(3))
    if status: return
    n += 1; h, w = struct.unpack('<2I', c.read(own + 0xd0, 8)); now = register; line.append(now); mode = c.word(MODE, 'B'); results.append((n, mode, now))
    camera_limit = {2: 2175, 3: 1215}.get(c.word(RANGE, 'B'), 4095)
    force = line[-DELAY] if len(line) >= DELAY else now
    c.write(at + 0x2670, made(force, w * h, n)); own_numbers[n] = made(camera_limit, w * h, n); own_numbers.pop(n - 40, None)
def copied(core):
    if c.reg(core, 'r0') != 2: return
    got = c.read(c.word(ITS_RESULT) + 0x2670, 0x600)
    read.append((n, next((n - k for k in sorted(own_numbers, reverse=True) if own_numbers[k] == got), None)))           # how many results old, None: numbers that the camera's own limit never gave
def reading(core):
    """The photo's exposure: `darker` brighter than live view is in the emulator's steady light."""
    if c.word(READING + 11, 'B') <= 1: c.write(READING + 2, struct.pack('<h', 1544 - 572 + 600 - darker))
register, dr, hunting = 4095, 1, 0
def we_wrote(core):
    """The register can't be looked at from here, so its writes are followed: the firmware's in 0xc40178, ours in set_limit()."""
    global register
    register = c.reg(core, 'r0'); ours_wrote.append((n, register))
def camera_wrote(core):
    global register
    register = c.word(c.reg(core, 'r1') + 2, 'H'); limits.append((n, register))
ours_wrote = []
stops = {READY: ready, COPY: copied, HANDLER: reading, 0x1715450: setting, WRITES: camera_wrote, sym['set_limit']: we_wrote}
def found():
    """What mods/highlight/ found, in short: 'R 4% G 12% B <1%', 'RAW ?1' with the reason if nothing can be said, None: nothing is full."""
    _, why, any_, *zone, r, g, b = struct.unpack('<12I', c.read(sym['marks'], 48))
    if why or not any_: return f'RAW ?{why}' if why else None
    return ' '.join(f'{n} {"<1" if x < 100 else (x + 50) // 100}%' for n, x, k in zip('RGB', (r, g, b), range(3)) if zone[2 * k] | zone[2 * k + 1])
t.run = lambda ms: c.run(ms, stops)
def alert(on): c.write(ALERT, bytes([on]))
def look(title, ms, want):
    """want: what has to be found at the end, None: none, 0: whatever it is."""
    read.clear(); limits.clear(); first = n; t.run(ms); c.screenshot(f'highlight-{CASE}-{title.replace(" ", "-").replace(",", "")}')
    ours = [x for x in results if x[0] > first and x[2] not in (4095, 2175, 1215)]
    old = [a for _, a in read]
    said = found()
    print(f'{c.ms / 1000:6.1f} s  {title}: mode {c.word(MODE, "B"):#x}, {n - first} results, ours stood in {len(ours)} {sorted({x[2] for x in ours})}, white balance read {len(old)}: as without us {old.count(0)}, kept ones {sum(bool(a) for a in old)} '
          f'(oldest {max([a for a in old if a], default=0)}), found {said!r}, marks {struct.unpack("<3I", c.read(sym["marks"], 12))}, steady {c.word(sym["steady"])}', flush=True)
    check('no number of ours reached the white balance', None not in old)
    if want != 0: check(f'found {want!r}', said == want or hunting and DELAY > 1 and said in (None, 'RAW ?8'))   # two results late, the emulator's restless exposure (right() below) has always moved on: then it says that it doesn't know
    return old, ours, first
def turns(): return dict(zip('open age own ours delay form tries rest waited unread since last test spoiled kept calm before late dark fault'.split(), struct.unpack('<20I', c.read(sym['turns'], 80))))
def camera_alone(title, ms, want=None):
    """Nothing of ours in that time."""
    old, ours, first = look(title, ms, want); check(f'the limit was the camera\'s all the time: {sorted({x[2] for x in results[-20:] if x[0] > first or not ms})}', not ours and not any(old))
t.turn('S' if CASE == 'S' else 'C')
if CASE == 'MOVIE':
    low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + 0x37c0 + 4 * 7, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2); t.run(2500)
t.run(1500)
if CASE == 'MENU':
    def by_hand(*rows):
        t.keys('menu left down down down down down right ' + ' '.join('down ' * k + 'right' for k in rows[:2]) + ' down' * rows[2] + ' menu'); t.run(300); c.screenshot('highlight-MENU-row')
        mark = n; t.run(1500); check('menu open: nothing of ours', all(x[2] in (4095, 2175, 1215) for x in results if x[0] > mark))
        
        for k in range(6):
            t.keys('back'); t.run(700)
            if not c.word(OPEN, 'B'): break
        mark = n; t.run(1000)
        if n == mark: t.keys('play'); t.run(3000)                       # the screen has gone to sleep over all those keys
    full = {(1, 27): 900}; by_hand(2, 13, 6); check(f'on by hand: {c.word(ALERT, "B")}', c.word(ALERT, 'B') == 1); look('on by hand', 2500, 'G <1%')
    t.keys('play'); t.run(1500); camera_alone('playback', 1500, 0); check(f'and stays so: {register}', register == 4095); t.keys('play'); t.run(6000); look('after playback', 2500, 'G <1%')
    by_hand(0, 13, 6); check(f'off by hand: {c.word(ALERT, "B")}', c.word(ALERT, 'B') == 0); camera_alone('off by hand', 1500)
elif CASE == 'MOVIE':
    alert(1); full = {(0, 27): 400}; camera_alone('film', 2000)
else:
    full = {(1, 27): 900}
    camera_alone('alert off', 1500)
    alert(1); old, ours, _ = look('one zone', 2500, 'G <1%'); print('  ', turns())
    check('its delay was found', turns()['delay'] == DELAY and not turns()['fault'])
    old, ours, first = look('the same', 3000, 'G <1%')
    check(f'steady; {len(ours)} results of {n - first} with our limit standing, {len(ours) / 3:.1f} a second', 2 <= len(ours) / 3 <= 4 and {x[2] for x in ours} <= set(range(2880, 2900)))
    check('white balance: every number as it would be without us, at two results\' delay some of them two results old', max(a or 0 for a in old) <= (DELAY > 1) * 2)
    full |= {(0, z): 5000 for z in (0, 1, 2, 8, 9, 63)}; look('more', 1500, 'R 9% G <1%')
    def range_is(r):
        global dr, hunting
        dr = r; hunting = 1; c.half_press(); t.run(400); c.half_press(False); t.run(1500)
    def right(own):
        """After a half press the emulator's live view goes between 544 and 597 for ever, for its light does not follow the exposure."""
        ours = [x[2] for x in results[-80:] if x[2] not in (4095, 2175, 1215)]; low, high = (4095 / 2 ** ((45 + 572 - live + 5) / 100) for live in (544, 597))
        check(f'the camera\'s limit is {own}, ours that of the raw file: {sorted(set(ours))}', turns()['own'] == own and ours and all(low - 3 <= x <= high + 3 for x in ours))
    range_is(3); darker = 245                               # the ISO of the photo is the same, the raw file gets 2 stops less than it says
    old, ours, _ = look('DR400', 3000, 'R 9% G <1%'); right(1215)
    check(f'white balance: at most {1 + DELAY} results old', max(a or 0 for a in old) <= 1 + DELAY)
    range_is(2); darker = 145; look('DR200', 2000, 'R 9% G <1%'); right(2175); range_is(1)
    darker = -50; look('live view brighter', 2000, 'RAW ?1'); full = {}; look('live view brighter, nothing full', 2000, None); darker = 45
    full = {(2, 36): 3000}; look('blue', 1500, 'B <1%')
    alert(0); t.run(100); camera_alone('off again', 1500)
    alert(1); look('on again', 1500, 'B <1%')
    # half press at each moment of a turn
    for k in range(4):
        while not turns()['open']: c.run(4, stops)
        c.run(5 * k, stops); c.half_press(); c.run(120, stops); camera_alone(f'half press {k}', 500); c.half_press(False); t.run(1200)
    look('after half presses', 2000, 'B <1%')
    while not turns()['open']: c.run(4, stops)
    c.half_press(); t.run(300); c.pin(camera.S2, False); t.run(400); c.pin(camera.S2, True); c.half_press(False); t.run(3000); read_none = [a for _, a in read]
    check('a picture taken: only the camera\'s numbers', None not in read_none); t.run(3000); c.screenshot(f'highlight-{CASE}-after-shot'); print('  ', turns(), c.word(OPEN, 'B'), hex(c.word(MODE, 'B')))
overlay, commands = t.start.flash(); check('nothing written to flash', not any(overlay) and not commands)
check('no failure, our code as it was', c.b.failure() == 'null' and not t.failed); check('the factory adjustments are as they were', t.factory == t.adjustments())
print('wrong:', bad); sys.exit(bool(bad))
