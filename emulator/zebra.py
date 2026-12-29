#!/usr/bin/env python3
"""The zebra stripes (mods/zebra/, docs/zebra.md) in the whole emulated camera, started from the card. After MODS="iso highlight zebra log" LONG_FILE=1 all/build.sh:

  ALL_BUILT=work/all-highlight-zebra-log-long emulator/python.sh emulator/zebra.py SCREEN|FINDER|WIDE|FILM|MENU|RGB|RAW|RAWFINDER|RAWLENS|HELD|HELDFINDER|HELDFLASH|SCENE [picture.bmp]

A made-up picture lies before the lens: white shapes on grey. After every look of our code the stripes on the layer are compared, point by point, with what follows from the picture that was shown
and the texts that are there. The six buffers of live view, those of the screen and those that the histogram, the tracking and the face detection read, are compared with the picture they were given:
nothing of ours may be in them. MENU: the alert is switched on by hand in the camera's menu. RGB: with the RGB histogram on the screen, when the camera keeps the task of our looks awake.
RAWLENS: a lens's data in memory, live view stopped down and the photo not (docs/highlight-warning.md). RAW, RAWFINDER: IMAGE QUALITY is changed by hand in the menu; a made-up statistics unit counts full points in some zones, by the limit that stands in its register, and the stripes have to lie there and nowhere else; DYNAMIC RANGE AUTO by hand, too.
HELD, HELDFINDER: with the AF-L button made AF-ON, SHUTTER AF off for AF-C and ULTRATRACK, all by hand: half press and AF-ON in AF-C and AF-S, and a series. While one is held faint stripes lie on all that is white; RAW has live view 0.06 stop brighter than the photo, too. Every line has to be good, else the script ends with 1. HELD S: only AF-S. HELDFLASH: short and long presses and photos, and whether the camera's own paint is seen on the way. Pictures: work/emu-out/zebra-CASE-*.png"""
import os, re, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CASE, FILE = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None; sys.argv = [sys.argv[0], 'nothing']          # try_all.py runs what it is told
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu', 'card', 'emulator', 'ultratrack/emulator')]
import camera, try_all, files
INKS, LAYERS, SHOWN, RING, SMALL = tuple(int(re.search(rf'\b{n} = (0x\w+)', open(os.path.join(ROOT, 'mods', 'zebra', 'ours.c')).read())[1], 16) for n in ('INK', 'FAINT')), (0x354d000, 0x384d000), 0x1de8668, 0x1cfbd80, 0x1cfbe60
RECEIVE, TASK, BLINKED, BLINKED_2, LAYER_SET, ALERT, WISH, OPEN, STATE = 0xcefb60, 0x86, 0x187b5a4, 0x1878d50, 0xcce63c, 0x119f7d0, 0x1cfb24c, 0x1180b20, 0x1cfb164
t = try_all.FromCard(); c, sym = t.c, files.symbols('mod-zebra'); t.name = 'zebra-' + CASE
bad, begun, looks, blinks, layers, wrong, spent, unfinished, inks, skipped, drawn = 0, None, 0, [], [], [], [], [], [], 0, 0
def inked(points): return sum(points.count(i) for i in INKS)
def check(what, good):
    global bad
    bad += not good; print('  ', what, '' if good else 'WRONG', flush=True)
def words(at, n=1): return struct.unpack(f'<{n}I', c.read(at, 4 * n))
def halves(at, n): return struct.unpack(f'<{n}H', c.read(at, 2 * n))
def front(): return words(sym['front'])[0]
def layer(k=None):
    wide, high = words(sym['wide'])[0], words(sym['high'])[0]
    return wide, high, words(LAYERS[(k or front()) - 1], wide * high)
def geometry():
    left, top, w, h, x, y, pitch = halves(SHOWN + 0x14, 4) + halves(SHOWN + 0x1c, 3); return left, top, left + w, top + h, x, y, pitch
def bright(d, at): return d[at] + d[at + 1]
def look_begins(core):
    """r1: the row of the picture that is looked at, r3: which pair of rows of the screen. The first of a slice: keep the whole picture and what was striped before, nothing if that was by the other rule."""
    global begun
    if begun is None:
        g = left, top, right, bottom, x0, y0, pitch = geometry()
        at = c.reg(core, 'r1') - ((max(2 * c.reg(core, 'r3'), top) - y0) * pitch + left - x0) * 2              # not SHOWN's: another picture may have come since it was read there
        begun = at, g, c.read(at, 1024 * 682 * 2), bytes(384 * 20) if words(sym['turned'])[0] else c.read(sym['want'], 384 * 20), c.b.instructions[1], (front(), drawn), []
    begun[-1].append(c.reg(core, 'r3'))
def raw_begins(core):
    """The first zone of a slice, by the counts. No pair of rows is compared with the picture then, only the layer with what is noted."""
    global begun
    if begun is None: begun = c.reg(core, 'r3'), geometry(), c.read(c.reg(core, 'r3'), 1024 * 400 * 2), c.read(sym['want'], 384 * 20), c.b.instructions[1], (front(), drawn), []
def stripe(x, y, block): return (x + y) // (4 * block)
def look_ends(core):
    """The task waits again after a slice of a look: are the right blocks wanted in its rows, by the picture, and is each point of the whole layer as noted? A slice may leave work to the next one."""
    global begun, looks, skipped
    if c.reg(core, 'r0') != TASK or begun is None: return
    (at, (left, top, right, bottom, x0, y0, pitch), d, was, count, then, pairs), begun = begun, None
    if (front(), drawn) != then or c.read(at, len(d)) != d: skipped += 1; return          # another picture or a new layer came in between; the look stops then
    wide, high, now = layer(); looks += 1; spent.append(c.b.instructions[1] - count); inks.append(inked(now))
    wanted, laid = (struct.unpack('<1920I', c.read(at, 384 * 20)) for at in (sym['want'], sym['have'] + (front() - 1) * 384 * 20))
    block = 3 if wide == 720 else 4; period = 4 * block; was = struct.unpack('<1920I', was); errors = 0; there, away = set(), set()
    yes = lambda bits, pair, k: bits[pair * 5 + k // 32] >> k % 32 & 1
    for y in range(high):
        pair = y // 2; into = 2 * pair % period; first = -into if into else -period; row = max(2 * pair, top); line = now[y * wide:(y + 1) * wide]
        is_there = set()
        if top <= y < bottom:
            for k in range(160):
                x = first + k // 2 * period + k % 2 * block; m = x + block // 2
                if not left <= m < right: continue
                if pair in pairs: errors += yes(wanted, pair, k) != (bright(d, ((row - y0) * pitch + (m - x0 & ~1)) * 2) >= 2 * (250 if yes(was, pair, k) else 253))
                if yes(laid, pair, k): is_there.update(range(max(x - y % 2, left), min(x - y % 2 + block, right)))
                if yes(wanted, pair, k): (there if yes(laid, pair, k) else away).add(stripe(x, 2 * pair, block))
        errors += sum((p in INKS) != (x in is_there and (p in INKS or p == 0)) for x, p in enumerate(line))
    unfinished.append(bool(there & away))                  # a large white area has only some of the stripes, but those from end to end
    if errors: wrong.append((looks, errors))
def layer_set(core):
    """on_layer has been: the buffer that is shown next, with the stripes already on it."""
    global drawn
    at = c.reg(core, 'r2'); drawn += 1
    if at in LAYERS and front(): layers.append((round(c.ms), inked(layer(front())[2])))
stops = {sym['FM_Zebra_look']: look_begins, sym['FM_Zebra_full']: raw_begins, RECEIVE: look_ends, LAYER_SET: layer_set, BLINKED: lambda core: blinks.append(c.reg(core, 'r0')), BLINKED_2: lambda core: blinks.append(c.reg(core, 'r0'))}
told = [None]
def tell(core):
    """Without the menu: what live view was told of the setting, each time it asks whether to paint."""
    if told[0] is not None: c.write(WISH, bytes(told)); c.b.reg_write(core, '{"Arm32": {"R": 0}}', told[0])
def alert(on): told[0] = on; c.write(WISH, bytes([on]))
stops[0x187b3a0] = tell; t.run = lambda ms: c.run(ms, stops)
def white(x, y): return (x - 200) ** 2 + (y - 150) ** 2 < 90 ** 2 or y < 30 or 400 < x < 404 or 500 < x < 620 and 300 < y < 310
def scene(is_white, dark=(90, 90, 90)):
    w, h = 640, 426; pixels = b''.join(bytes((255, 255, 255) if is_white(x, y) else dark) for y in range(h - 1, -1, -1) for x in range(w))
    c.b.set_scene_picture(bmp=b'BM' + struct.pack('<IIIIiiHHIIiiII', 54 + len(pixels), 0, 54, 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0) + pixels)
def ink(): return inked(layer()[2])
def pictures_are_clean(what):
    """Every buffer of live view has only the few tones of the made-up picture: a stripe in it would be another one, half as bright."""
    tones, buffers = set(), 0
    for ring, n in (RING, 8), (SMALL, 7):
        for k in range(n):
            at, state, pitch, w, h = words(ring + 28 * k, 5)
            if state & 255 in (0, 1, 2) or not w: continue
            d = c.read(at, pitch * h * 2); buffers += 1
            # inside of the circle and of the grey, away from the edges
            for x, y in (200, 150), (180, 120), (230, 190), (300, 300), (100, 330):
                x, y = x * w // 640, (y + (27 if w == 640 else 0)) * h // (480 if w == 640 else 426)
                patch = [d[(yy * pitch + xx) * 2 + 0] for yy in range(y, y + 16) for xx in range(x & ~1, (x & ~1) + 24, 2)]; tones.add(max(patch) - min(patch))
    check(f'{what}: {buffers} pictures of live view, those for the histogram and the tracking too, are even where stripes lie over them, {sorted(tones)}', buffers >= 3 and max(tones) <= 1)
def strength(what, faint):
    """All that lies there is of one strength. Asked when a look after the change is done."""
    now = layer()[2]; n = [now.count(i) for i in INKS]; check(f'{what}: strong {n[0]} points, faint {n[1]}', not n[not faint])
def look_at(what, ms, stripes=None, blinking=False):
    global looks
    looks = 0; del blinks[:], layers[:], wrong[:], spent[:], unfinished[:], inks[:]; t.run(ms); n = ink() if front() else 0; c.screenshot(f'zebra-{CASE}-{what.replace(" ", "-").replace(",", "")}')
    print(f'{c.ms / 1000:6.1f} s  {what}: state {c.word(STATE, "B")}, screen {words(sym["wide"])[0]}, {looks} looks compared, {sum(unfinished)} of them with a stripe not whole, ink {sorted(set(inks))[:6]}, at the end {n}, layer drawn {len(layers)} times {layers[:4]}, '
          f'blink {sum(blinks)} of {len(blinks)}, instructions of core 1 in a look {min(spent, default=0)}-{max(spent, default=0)}', flush=True)
    # the emulated exposure hunts for ever: white comes and goes as a whole, and the stripes with it. Half pressed it stands still
    if stripes is not None: check('stripes' if stripes else 'no stripes', any(inks) if stripes else not n)
    check(f'every point as it should be {wrong[:3]}', not wrong)
    check('the camera\'s own alert ' + ('blinks' if blinking else 'is off'), any(blinks) and not all(blinks) if blinking else not any(blinks)); return n
t.turn('C'); scene(white); t.run(2500)
def by_hand(*rows):
    t.keys('menu left down down down down down right ' + ' '.join('down ' * k + 'right' for k in rows[:2]) + ' down' * rows[2] + ' menu'); t.run(300)
    for k in range(6):
        t.keys('back'); t.run(700)
        if not c.word(OPEN, 'B'): break
    if c.word(STATE, 'B') != 4: t.keys('play'); t.run(3000)                      # the screen has gone to sleep over all those keys
if CASE == 'MENU':
    look_at('alert off', 1000, False); own = c.read(LAYERS[front() - 1], 720 * 480 * 4)
    by_hand(2, 13, 6); check(f'on by hand: {c.word(WISH, "B")}', c.word(WISH, 'B') == 1); look_at('on by hand', 1500, True)
    t.keys('menu'); look_at('menu', 1000, False, blinking=True); t.keys('back'); t.run(1000); look_at('after the menu', 1000, True)
    t.keys('q'); look_at('quick menu', 1000, False, blinking=True); t.keys('back'); t.run(1000)
    t.keys('play'); look_at('playback', 1000, False); t.keys('play'); t.run(6000); look_at('after playback', 1000, True)
    by_hand(0, 13, 6); check(f'off by hand: {c.word(WISH, "B")}', c.word(WISH, 'B') == 0); look_at('off by hand', 1000, False)
elif CASE == 'FILM':
    low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + 0x37c0 + 4 * 7, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2); t.run(2500)
    alert(1); look_at('film', 2500, False, blinking=True); print('   state', c.word(STATE, 'B'))
elif CASE == 'RGB':
    def key(name, ms=150, after=700): c.key(name); t.run(ms); c.key(name, False); t.run(after)
    def button(): c.pin((6, 4), False); t.run(150); c.pin((6, 4), True); t.run(500)
    key('back', 3000)                                                                 # the list of what a button does; HISTOGRAM for the one in front
    for name in ['down'] * 7 + ['right', 'up', 'up', 'up']: key(name)
    key('menu'); c.half_press(); t.run(400); c.half_press(False); t.run(4000)
    for k in range(3):
        if c.word(OPEN, 'B'): key('back', 150, 3000)
    messages = []; stops[0x18be8d8] = lambda core: messages.append(c.ms)
    alert(1); t.run(2000); look_at('without it', 1000, True); button(); check(f'the RGB histogram is shown: {c.word(0x1cfb294, "B")}', c.word(0x1cfb294, 'B') == 4); messages.clear()
    look_at('RGB histogram', 1500, True); check(f'the task was called {len(messages)} times', len(messages) > 5)
    scene(lambda x, y: False); t.run(1500); look_at('nothing bright', 1500, False); check('and none laid with a new layer', layers and not any(n for _, n in layers))
    scene(white); t.run(500); look_at('bright again', 1000, True); button(); look_at('without it again', 1500, True)
elif CASE.startswith(('RAW', 'HELD')):
    places, slower = None, 0                                                             # RAWLENS: the lens's places of the photo and of live view
    darker, full, register = 45, {}, 4095                                     # {(colour, zone): share of its points}
    def result(core):
        """What the unit counted with the limit that stands there, one result late. Everything but the full points is at 400."""
        at, own = c.reg(core, 'r1'), c.reg(core, 'r2')
        if c.reg(core, 'r0'): return
        if words(own + 0xd0)[0] > 8: c.write(0x1d6fa6e, struct.pack('<2h', 1572 - slower, 600))                              # the emulated exposure hunts between two values for ever, and nothing would ever be counted: said to stand still, 0.45 stop darker than the photo. Not while a press is held: AF-S with AF-ON would really go so dark
        h, w = words(own + 0xd0, 2); limit = register; sums, count = [], []
        for colour, part in enumerate((8, 20, 8)):
            for z in range(64):
                whole = h * w * part // 36; top = int(full.get((colour, z), 0) * whole); low = whole - top
                sums.append((low * 400 if limit >= 400 else 0) + (top * 4095 if limit >= 4095 else 0)); count.append((low if limit >= 400 else 0) + (top if limit >= 4095 else 0))
        c.write(at + 0x2670, struct.pack('<384I', *sums, *count))
        if places: c.write(0x1d6fa72, bytes([places[1]]))
    def limit_is(value):
        global register
        register = value
    def reading(core):
        if c.word(0x1c21ac4 + 11, 'B') <= 1: c.write(0x1c21ac4 + 2, struct.pack('<h', 1544 - 572 + 600 - slower - darker))
        if places: c.write(0x1c21ac4 + 4, bytes([places[0]])); c.write(0x1d6fa72, bytes([places[1]]))
    high_sym = files.symbols('mod-highlight')
    stops |= {0x1836ee0: result, 0xc40178: lambda core: limit_is(c.word(c.reg(core, 'r1') + 2, 'H')), high_sym['set_limit']: lambda core: limit_is(c.reg(core, 'r0')), 0x16058e8: reading}
    def raw(): return c.read(0x10cd5e0 + c.word(0x10c2fe0) * 0x1fa0 + 0xb2, 1)[0]
    def quality(keys, want):
        t.keys(keys)
        for _ in range(6):
            t.keys('back'); t.run(600)
            if not c.word(OPEN, 'B'): break
        if c.word(STATE, 'B') != 4: t.keys('play'); t.run(3000)
        c.write(ALERT, b'\1'); check(f'IMAGE QUALITY by hand: RAW recorded {raw()}', raw() == want); t.run(2500)
    def inside(what):
        """Ink only in the zones with full points, and in each of them. The emulated picture is all black now and then, when its exposure hunts; no stripe then, so more than one moment is looked at."""
        seen, out = set(), 0
        for _ in range(40):
            wide, high, now = layer(); left, top, right, bottom = geometry()[:4]; w, h = right - left, bottom - top
            for y in range(0, high, 3):
                for x in (x for x, p in enumerate(now[y * wide:(y + 1) * wide]) if p in INKS):
                    u, v = (x + .5 - left - w / 2) / (w * 31 / 250) + 4, (y + .5 - top - h / 2) / (w * 2 / 25) + 4; out += not {int(v + d) * 8 + int(u + e) for d in (-.08, .08) for e in (-.08, .08)} & zones; seen.add(int(v) * 8 + int(u))
            if zones <= seen: break
            t.run(47)
        check(f'{what}: zones with stripes {sorted(seen & zones)}, {out} points outside', not out and zones <= seen); strength(what, False)
    if CASE.endswith('FINDER') and CASE != 'HELDFINDER': c.pin((0, 15), False); c.run(200); c.pin((0, 15), True); t.run(3000)
    def everywhere(what):
        wide, high, now = layer(); n = inked(now[:wide * high // 4]); left, top, right, bottom, x0, y0, pitch = geometry(); row = c.read(c.word(SHOWN + 0x2c) + ((top + 60 - y0) * pitch + 200) * 2, 4); y = bright(row, 0) / 2
        if y < 253: print(f'   {what}: not tried, the light has settled where the white is only {y}'); return          # stripes begin at 253, and stay until 250
        check(f'{what}: stripes on the white ({y}) outside of the zones, too, {n} points', n > 500); strength(what, True)
    scene(lambda x, y: y < 250); zones = {18, 19, 28}; full = {(1, z): .2 for z in zones} | {(0, z): .2 for z in zones}
    c.write(ALERT, b'\1'); alert(1); t.run(500); look_at('JPEG only', 1500, True); quality('menu left right down right', 0); quality('menu left right right down menu', 0); quality('menu left right right down menu', 1)
    look_at('FINE and RAW', 3000, True); check(f'the screen is that of the case: {words(sym["wide"])}', (words(sym['wide'])[0] == 1024) == (CASE == 'RAWFINDER')); inside('by the counts'); pictures_are_clean('by the counts') if CASE == 'RAW' else None
    if CASE.startswith('HELD'):
        import af_on; os.makedirs(os.path.join(ROOT, 'work', 'emu-out', 'af-on'), exist_ok=True)
        on = lambda down: c.pin(af_on.AF_L, not down)
        for name in ('up', 'down', 'menu'): c.key(name); t.run(150); c.key(name, False); t.run(900)
        af_on.set_af_on(c, t.run); af_on.shutter_af_off(c, t.run)
        if CASE == 'HELDFINDER': c.pin((0, 15), False); t.run(200); c.pin((0, 15), True); t.run(3000)
        for _ in range(4):
            if not c.word(OPEN, 'B') and not c.word(0x1cfb273, 'B'): break
            t.keys('back'); t.run(2500)
        on(1); t.run(500); on(0); t.run(2500); c.write(ALERT, b'\1')
        def lit(press):
            """Hold. The hunting exposure stands still then, now and then where all is black: once more."""
            for k in range(20):
                press(True); t.run(250); left, top, right, bottom, x0, y0, pitch = geometry()
                if bright(c.read(c.word(SHOWN + 0x2c) + ((top - y0 + 60) * pitch + 200) * 2, 4), 0) >= 508: return
                press(False); t.run(500 + 37 * k)
            press(True); t.run(250)
        if CASE == 'HELDFLASH': by_hand(2, 13, 6); check(f'the alert on by hand: {c.word(WISH, "B")}', c.word(WISH, 'B') == 1)          # else live view is told 0 for a moment when it comes back from a photo; the real camera says 1 all the time (its log)
        def flashes(switch):
            """Short and long presses at every moment of the paint's half seconds, and a photo: is the camera's own paint given in any picture on the way?
            The emulated camera is through state 2 in no time; the real one takes 80 to 100 ms (docs/zebra.md). So whoever asks for the paint finds 2 there for 100 ms after each press and letting go."""
            slow, real = [0, 0], [None]
            def asked(core):
                tell(core); real[0] = c.read(STATE, 1) if slow[0] <= c.ms < slow[1] else None
                if real[0]: c.write(STATE, b'\2')
            def answered(core):
                if real[0]: c.write(STATE, real[0]); between.append(c.reg(core, 'r0'))
                blinks.append(c.reg(core, 'r0'))
            def go(press, down): slow[:] = c.ms + 30, c.ms + 130; press(down)
            stops[0x187b3a0], stops[BLINKED] = asked, answered
            for name, press, long in ('half press', c.half_press, 700), ('AF-ON', on, 700), ('short half press', c.half_press, 150), ('short AF-ON', on, 150), ('photo', None, 0):
                paint, bare, states, between = [], [], [], []; del blinks[:]; first = None
                def watch(ms):
                    until = c.ms + ms
                    while c.ms < until:
                        k = len(blinks); t.run(15); state = tuple(c.word(a, 'B') for a in (STATE, 0x1d6fa6c, OPEN, 0x1cfb273, 0x1cfb274, WISH, ALERT, sym['able_then'], sym['front'], sym['ours']))
                        if not states or states[-1][1:] != state: states.append((round(c.ms - first), *state))
                        paint.extend(round(c.ms - first) for b in blinks[k:] if b)
                        if not front() or not ink(): bare.append(round(c.ms - first))
                for k in range(7):
                    first = c.ms; watch(120)
                    if press: go(press, True); watch(long); go(press, False)
                    else: go(c.half_press, True); watch(300); c.pin(camera.S2, False); watch(200); c.pin(camera.S2, True); go(c.half_press, False); watch(1500)
                    watch(700 + 71 * k)
                    if k == 0: print(f'   AF-{switch}, {name}: ms, live view, sensor, menu, INFORMATION, other view, alert, for the counts too, able_then, front, ours: {states}')
                print(f'   AF-{switch}, {name}: without a stripe at {len(bare)} looks, ms {bare[:12]}'); check(f'AF-{switch}, {name}: the camera\'s own paint in {len(paint)} of {len(blinks)} pictures, {len(between)} of them asked for between two states, ms from the beginning {paint[:12]}', len(between) > 10 and not paint)
        for switch in FILE or 'CS':
            if CASE == 'HELDFLASH': t.turn(switch); c.write(ALERT, b'\1'); t.run(2500); flashes(switch); continue
            t.turn(switch); c.write(ALERT, b'\1'); t.run(2500)                     # the settings are read anew then, and our byte is gone
            for name, press in ('AF-ON', on), ('half press', c.half_press):
                what = f'AF-{switch}, {name}'; look_at(what + ' to come', 1000, True); inside(what + ' to come'); lit(press); check(f'held: live view {c.word(STATE, "B")}, follower {c.word(0x1cfb398, "B")}', c.word(STATE, 'B') in ((5, 6) if switch == 'C' else (7, 8)))
                look_at(what, 3000, True); everywhere(what); press(False); look_at(what + ', let go', 1200, True); inside(what + ', let go')
        low, high = sorted(struct.unpack('<HH', c.read(c.word(camera.CONFIGURATION) + 0x37c0 + 4 * 6, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2); t.run(2500)         # the drive dial at CH
        c.write(ALERT, b'\1'); t.run(1500); lit(on); c.half_press(); t.run(300); c.pin(camera.S2, False); states = []
        for _ in range(25): t.run(60); states.append(c.word(STATE, 'B'))
        c.pin(camera.S2, True); c.half_press(False); print('   the series: live view', states)
        for k in range(8):
            t.run(500)
            if c.word(STATE, 'B') in (3, 4, 5, 6, 7, 8): break
        print(f'   {500 * k + 500} ms after it: live view', c.word(STATE, 'B'))
        if c.word(STATE, 'B') in (5, 6, 7, 8): on(0); t.run(700); lit(on); look_at('after the series, AF-ON again', 1500); everywhere('after the series')
        on(0); t.run(1500); look_at('after the series, let go', 1000)
    elif CASE == 'RAWLENS':
        # a lens's data as a real one leaves them (docs/highlight-warning.md): f/2 at place 1, 19 places, 1/1000 stop. Live view stopped down to place 9, the photo at f/2: 2.67 stops more light (the emulated lens says that it loses none, 0x1a0009), and a time 1.63 stops shorter: 1.04 in all
        def lens(row): c.write(0x2c68000 + 0x1a0f80, bytes([1, 0, 19])); c.write(0x2c68000 + 0x1b2400, struct.pack('<31h', *row, *[0] * (31 - len(row))))
        was = c.read(0x2c68000 + 0x1a0f80, 3), c.read(0x2c68000 + 0x1b2400, 62)
        def limit(): return struct.unpack('<20I', c.read(high_sym['turns'], 80))[3]
        old = limit(); lens([2000 + 1000 * (p - 1) // 3 for p in range(19)]); places, slower = (1, 9), 300; darker = 45 - 208; t.run(1500); look_at('live view stopped down', 3000, True); inside('live view stopped down')
        print('   plan', struct.unpack('<8i', c.read(high_sym['plan'], 32)), 'why', c.word(high_sym['marks'] + 4))
        check(f'limit of ours {old}, now {limit()}', abs(limit() - 4095 / 2 ** 1.09) < 40)
        places = 1, 1; darker = 45; t.run(1500); look_at('the same aperture', 1500, True); inside('the same aperture')
        lens([0] * 19); places = 1, 9; t.run(3000); look_at('a lens without a table', 3000, True); strength('a lens without a table', True)
        c.half_press(); t.run(300); look_at('half pressed', 1500, True); everywhere('half pressed'); c.half_press(False); t.run(500); look_at('let go', 2500, True); strength('let go', True)
        c.write(0x2c68000 + 0x1a0f80, was[0]); c.write(0x2c68000 + 0x1b2400, was[1])
    else:
        zones = {20, 26}; full = {(1, 20): .1, (0, 26): .3}; t.run(1000); look_at('other counts', 1500, True); inside('other counts')
        full = {}; t.run(1500); print('   counts', struct.unpack('<12I', c.read(high_sym['marks'], 48))); look_at('white, but safe', 2000, False)
        full = {(1, 20): .1, (0, 26): .3}; t.run(1500); c.half_press(); t.run(250); look_at('half pressed', 1000, True); everywhere('half pressed'); t.run(1200); look_at('half pressed for more than two seconds', 1500, True); everywhere('still'); c.half_press(False); look_at('let go', 2500, True); inside('let go')
        for k in range(3): c.half_press(); t.run(500); c.half_press(False); t.run(700)
        look_at('after short half presses', 1500, True)
        darker = -6; t.run(3000); look_at('live view a little brighter', 3000, True); everywhere('a little brighter'); c.half_press(); t.run(300); look_at('brighter, half pressed', 2500, True); everywhere('brighter, half pressed'); c.half_press(False); look_at('brighter, let go', 2500, True); everywhere('brighter, let go')
        darker = 45; t.run(1500); look_at('darker again', 2000, True); inside('darker again')
        quality('menu left right down down down down right up menu', 1); look_at('DR AUTO', 1500, False, blinking=True); c.half_press(); t.run(300); look_at('DR AUTO, half pressed', 2500, True); everywhere('DR AUTO, half pressed'); c.half_press(False); t.run(500); look_at('DR AUTO, let go', 1500, False, blinking=True)
        quality('menu left right right down menu', 1); look_at('DR100 again', 1500, True); inside('DR100 again')
        quality('menu left right up up up up right down down menu', 1); look_at('RAW alone', 2000, True); inside('RAW alone')
        quality('menu left right right up up up up menu', 0); look_at('JPEG only again', 1500, True); c.half_press(); t.run(1500); wide, high, now = layer(); check('stripes on the white outside of the zones, too', inked(now[:wide * high // 4]) > 500); strength('JPEG only, held', False)
elif CASE == 'SCENE':
    with open(FILE, 'rb') as f: c.b.set_scene_picture(bmp=f.read())
    alert(1); t.run(300); c.half_press(); t.run(500); look_at('picture', 1500, True)
else:
    if CASE == 'FINDER': c.pin((0, 15), False); c.run(200); c.pin((0, 15), True); t.run(3000)
    if CASE == 'WIDE': t.keys('menu right right down menu back back'); t.run(1000)
    look_at('alert off', 700, False)
    # the first look comes within a quarter of a second; until then the camera's own paint may blink
    alert(1); t.run(300); n = look_at('alert on', 1500, True); pictures_are_clean('stripes on'); wide, high, first = layer()
    check(f'the screen is that of the case: {wide} x {high}, {geometry()}', (wide == 1024) == (CASE == 'FINDER') and (geometry()[1] == 37) == (CASE == 'WIDE'))
    look_at('three seconds more', 3000, True); check('laid before the new layer is shown', any(n for _, n in layers) or CASE == 'WIDE' and not layers); pictures_are_clean('after hundreds of pictures')
    old = len(wrong)
    for k in range(12): scene(lambda x, y: white(x - 15 * k, y - 8 * k)); t.run(90)
    look_at('it moved', 800, True)
    scene(lambda x, y: False); look_at('nothing bright', 800, False); scene(white); look_at('bright again', 800, True)
    c.half_press(); t.run(250); look_at('half pressed', 3000, True); pictures_are_clean('half pressed'); still = next((k for k, n in enumerate(inks) if set(inks[k:]) == {n}), 0); check(f'the light stands still, and so do the stripes: {inks[-1:]} points, the same since slice {still} of {looks}', looks > 50 and still < 20); c.half_press(False); t.run(500); look_at('let go', 800, True)
    scene(lambda x, y: True); look_at('all white', 1000, True); scene(white); look_at('and back', 800, True)
    c.half_press(); t.run(300); c.pin(camera.S2, False); t.run(400); c.pin(camera.S2, True); c.half_press(False); t.run(4000); look_at('after a photo', 1000, True)
    # the looks stay away: the camera's own alert has to be back. The task is held up in the debugger
    real = stops[RECEIVE]; held = [0]
    def hold(core):
        if c.reg(core, 'r0') == TASK: c.b.reg_write(core, '{"Arm32": {"R": 2}}', 3000); held[0] += 1
    stops[RECEIVE] = hold; look_at('looks held up', 2900, None, blinking=True); stops[RECEIVE] = real; t.run(400); check(f'held {held[0]} times', held[0] == 1); look_at('and there again', 1000, True)
    alert(0); look_at('off again', 700, False)
    left = [inked(layer(k)[2]) for k in (1, 2)]; print('   ink in the two buffers', left)
overlay, commands = t.start.flash(); check('nothing written to flash', not any(overlay) and not commands)
check('no failure, our code as it was', c.b.failure() == 'null' and not t.failed); check('the factory adjustments are as they were', t.factory == t.adjustments())
print('wrong:', bad); sys.exit(bool(bad))
