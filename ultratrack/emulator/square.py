#!/usr/bin/env python3
"""The firmware's own green boxes in AF-C Wide/Tracking, and the trial patch ultratrack/square/ that draws one at the follower's place.

  emulator/python.sh ultratrack/emulator/square.py stock|one|square NAME --frames DIR [--none] [--late MS] [--arm] [--held] [--record]      work/emu-out/square/NAME-*.png, NAME.json
  emulator/python.sh ultratrack/emulator/square.py modes stock|square --frames DIR                    other modes and screens: NAME-modes-*.png, NAME.modes
  emulator/python.sh ultratrack/emulator/square.py sizes 3:2|16:9|1:1 FILE --frames DIR               sizes and places given by us, and the follower's own start on some
                                                                                           focus points: work/emu-out/square-size/; FILE: square.bin
  emulator/python.sh ultratrack/emulator/square.py memory                                             the memory where the firmware draws a box, for ultratrack/tests/test_square.py
  work/venv/bin/python -I ultratrack/emulator/square.py same                                          which of those differ between the two
  work/venv/bin/python -I ultratrack/emulator/square.py lag NAME DIR          how far the boxes trail, from the frames kept by --record (NAME.record)

stock: as it is. one: only tuning byte 0x1650d = 1, the firmware's own switch for one box on the follower's focus point. square: that
and the hook, which puts it at the follower's place. --none: the measurement gives no distance, as while the subject is unreadable.
--arm: with the movement prediction of arm/ (follow.py prepare); the original follower mostly loses these swings.
--held: a follower that never fails: after each search its area is put where the subject is in that picture. For the delay alone.
--late: the picture moves on only this long after the press. --record: keeps every frame of the screen, 60 per second.
Set FUJI_INSTRUCTIONS_PER_TICK (4) or FUJI_RENDERER_TICKS_PER_PIXEL (1) for another speed of the processor or the 2D renderer.

The emulator's lens and sensor give no focus measurement, so the AF task ends every request with an empty result and nothing is drawn.
Here the result is filled in where it is handed over (0x1769a44, r0): "a result", its quality, and a group of five points around the
follower's focus point. That is INVENTED input: neither the choice of the point nor the group is tested by this.
"""
import json, os, pickle, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', '..', 'emulator')]
import camera, follow, watch

OUT = os.path.join(camera.OUT, 'square')
CODE, HOOK, REPLACED = 0x23d80, 0x24f8df0, bytes.fromhex('280905e310a99feb')     # movw r0, #0x5928; bl 0xce323c. At CODE: the size, code behind it
ONE, RESULT, SEND, POINT = 0x1650d, 0x1769a44, 0x16380b0, 0xd2e2c0          # tuning byte; result of a measurement; to the ui; pointer to the follower's point
FOLLOWED, SUBMIT, SHOWN = 0x17af6f8, 0x2753190, 0x2751af0                      # after the follower's result; ui is done with a picture; it is on the screen
GREEN = 0, 195, 0                                                            # the boxes' colour in screen pictures
DRAWN = 0x24f8e94                                                           # just before the box is drawn: x and y are final

def patch(c, file=os.path.join(camera.ROOT, 'work', 'square', 'square.bin')):
    with open(file, 'rb') as f:
        code = f.read()
    assert c.read(HOOK, 8) == REPLACED and not any(c.read(CODE, len(code))), 'not the original there'
    c.write(CODE, code)
    c.write(HOOK, struct.pack('<2I', 0xe51ff004, CODE + 4))                 # ldr pc, [pc, #-4]
    c.write(0x17fef8, b'\1')                # one_box of square.S

def fill(c, core, none=False):
    """The invented result of a measurement: five points around the follower's."""
    p, (x, y) = c.reg(core, 'r0'), struct.unpack('<2i', c.read(c.word(POINT), 8))
    c.write(p, bytes((1, 1, 2 if none else 0, 0)) + struct.pack('<3hB', 500, 500, 0, 1))
    group = [] if none else [(x, y), (x - 1, y), (x, y - 1), (x + 1, y), (x, y + 1)]
    c.write(p + 0xc, struct.pack('<4iB', x, y, x, y, len(group)))
    c.write(p + 0x20, struct.pack(f'<{2 * len(group)}i', *[v for q in group for v in q]))

def green(a):
    """Middles of the green boxes on a screen picture (rows, columns, RGB): None without one, else (x, y) of the frame around all."""
    import numpy as np
    y, x = np.nonzero((abs(a[:400].astype(int) - GREEN) < 6).all(-1))           # below 400: the focus dot
    if len(x) < 40:
        return None
    return (x.min() + x.max()) / 2, (y.min() + y.max()) / 2

def trail(box, subject, ms=1000 / 60):
    """For each frame of the screen: how far the box is from the subject, and how long ago the subject was where the box is now.
    box, subject: x per frame; the subject's own path must run one way only (the swing). Time ago: None where the subject is held."""
    out = []
    for i, (b, s) in enumerate(zip(box, subject)):
        ago = None
        if b is not None:
            for k in range(i, 0, -1):                       # back in time to the piece of the path that contains the box's place
                lo, hi = sorted((subject[k - 1], subject[k]))
                if lo <= b <= hi and hi - lo > 2:
                    ago = (i - k + (b - subject[k]) / (subject[k - 1] - subject[k])) * ms
                    break
        out.append((None if b is None else b - s, ago))
    return out

def lag(name, folder):
    import numpy as np
    with open(os.path.join(OUT, name + '.record'), 'rb') as f:
        w, h, frames_kept = pickle.load(f)
    small = lambda a: a[40:-40:12, 40:-40:12].astype(float).mean(-1)
    screens = [np.frombuffer(zlib.decompress(z), np.uint8).reshape(h, w, 3) for z in frames_kept]
    with open(os.path.join(folder, 'true.json')) as f:
        true = [watch.place(*p, w, h) for p in json.load(f)]
    pictures = []
    for p in follow.pictures(folder):
        at, pw, ph = (struct.unpack_from('<i', p, o)[0] for o in (10, 18, 22))
        a = np.frombuffer(p, np.uint8, offset=at)[:(pw * 3 + 3 & ~3) * abs(ph)].reshape(abs(ph), -1)[:, :pw * 3].reshape(abs(ph), pw, 3)
        a = a[::-1] if ph > 0 else a
        pictures.append(small(a[np.arange(h) * abs(ph) // h][:, np.arange(w) * pw // w]))
    norm = lambda a: (a - a.mean()) / a.std()
    pictures = np.array([norm(a) for a in pictures])
    shown = [int(np.argmax((pictures * norm(small(s))).mean((1, 2)))) for s in screens]       # which picture the screen shows
    boxes = [green(s) for s in screens]
    subject = [true[k][0] for k in shown]
    box = [b and b[0] for b in boxes]
    first = next(i for i, k in enumerate(shown) if abs(true[k][0] - true[0][0]) > 2)
    off = np.nanmedian([np.nan if b is None else b - s for b, s in zip(box[:first], subject)])      # where it lies while all is still
    result = trail([None if b is None else b - off for b in box], subject)
    speed = np.abs(np.gradient(subject))
    rows = [(i, d, ago) for i, (d, ago) in enumerate(result) if i >= first]
    swing = [r for r in rows if r[0] < first + 45 and r[1] is not None]             # the turn and 0.5 s after it
    d = np.abs([r[1] for r in swing])
    agos = [r[2] for r in swing if r[2] is not None and abs(r[1]) > 8]
    steps = [abs(b - a) for a, b in zip(box[first:], box[first + 1:]) if a is not None and b is not None]
    catch = next((i for i in range(first, len(box)) if all(x[0] is not None and abs(x[0]) < 30 for x in result[i:i + 12])
                  and abs(subject[i] - true[-1][0]) < 30), None)
    print(f'{name}: at rest {off:+.0f} px; {len(swing)} frames, no box in {sum(r[1] is None for r in rows)}; distance mean {d.mean():.0f}, 95 % {np.percentile(d, 95):.0f}, '
          f'most {d.max():.0f} px; behind by mean {np.mean(agos or [0]):.0f}, longest {np.max(agos or [0]):.0f} ms; steps {sum(s > 2 for s in steps)}, largest {max(steps):.0f} px; '
          f'on the subject for good after {"never" if catch is None else round((catch - first) * 1000 / 60)} ms; fastest {speed.max() * 60:.0f} px/s')
    if '-v' in sys.argv:
        for i in range(max(0, first - 3), min(first + 45, len(box))):
            print(i, 'picture', shown[i], 'subject', round(subject[i]), 'box', box[i], 'ago', result[i][1] and round(result[i][1]))

def modes(what, frames):
    """The same steps on the original and with the patch: a picture of the screen in each mode, with a focus result as in main."""
    camera.Camera.area_mode = lambda c: None                # single point, as the settings are
    kept, boxes = {}, []
    def start():                        # a fresh camera for each group of modes: the menu opens where it was left
        f = follow.Follow(levels=False)
        c = f.c
        if what == 'square':
            c.write(c.word(camera.CONFIGURATION) + ONE, b'\1')
            patch(c)
        def drawn(core):
            h, w, y, x = struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))
            boxes.append((c.read(c.reg(core, 'r11') - 0xc0, 1)[0], x, y, w, h))
        stops = {RESULT: lambda core: fill(c, core), DRAWN: drawn}
        def look(name, press=True, settle=1000):
            f.show(frames, settle, extra=stops)
            del boxes[:]
            if press:
                c.half_press()
                f.show(frames, 900, extra=stops)
            c.screenshot(f'square/{what}-modes-{name}')
            kept[name] = [(out, w, h, zlib.compress(bytes(rgba), 1)) for out, _, w, h, rgba in c.b.display_frames()]
            if press:
                c.half_press(False)
                f.show(frames, 500, extra=stops)
            print(name, 'AF area mode', c.read(camera.SETTINGS + 0xa5, 1)[0], 'boxes (kind, x, y, w, h)', sorted(set(boxes))[:6], c.b.failure())
        return c, look
    def keys(c, *names):
        for k in names:
            c.key(k); c.run(150); c.key(k, False); c.run(700)
    c, look = start()
    look('single')
    keys(c, 'menu'); look('menu', press=False); keys(c, 'back')
    keys(c, 'play'); look('playback', press=False, settle=3000)
    c, look = start()
    keys(c, 'menu', 'left', 'down', 'right', 'down', 'right', 'down', 'menu', 'back', 'back'); look('zone')     # as watch.choose_tracking
    c, look = start()
    watch.choose_tracking(c); look('tracking')
    for mode in 'S', 'C':
        for pin, high in zip((9, 10), camera.FOCUS[mode]):
            c.pin((10, pin), bool(high))
        if mode == 'S':
            look('tracking-afs')
    part = lambda address, registers: [c.b.xpp_i2c_part_input('i2c1', address, r, v) for r, v in registers.items()]
    part(0x1c, {1: 0, 2: 0, 3: 0xc0, 4: 0, 5: 0xfa, 6: 0x40}); look('tracking-turned', settle=3000)             # gravity along y instead of x
    part(0x1c, {1: 0xc0, 2: 0, 3: 1, 4: 0xa0}); c.run(2000)
    part(0x39, {0x18: 0, 0x19: 3, 0x13: 0x20}); look('tracking-viewfinder', settle=3000)                       # an eye at the viewfinder
    c, look = start()
    keys(c, 'menu', 'right', 'right', 'down', 'menu', 'back', 'back')       # 16:9, as in endure.py
    watch.choose_tracking(c)
    for k in range(3):                      # BACK also changes what the screen shows; it is not known where the last one left it
        look(f'tracking-16x9-{k}'); keys(c, 'back')
    with open(os.path.join(OUT, what + '.modes'), 'wb') as o:
        pickle.dump(kept, o)

def sizes(shape, file, frames):
    """The square in given sizes and places; and for some focus points, where the firmware draws its box and where the hook puts the follower's area."""
    camera.Camera.area_mode = lambda c: None
    f = follow.Follow(levels=False)
    c, name, given, seen = f.c, 'square-size/' + shape.replace(':', 'x'), [None], []
    os.makedirs(os.path.join(camera.OUT, 'square-size'), exist_ok=True)
    c.write(c.word(camera.CONFIGURATION) + ONE, b'\1')
    patch(c, file)
    f.show(frames, 300)
    def keys(*names):
        for k in names:
            c.key(k); c.run(150); c.key(k, False); c.run(700)
    if shape != '3:2':
        keys('menu', 'right', 'right', *['down'] * (1 + (shape == '1:1')), 'menu', 'back')              # one BACK: the shooting screen stays as it was
    watch.choose_tracking(c)
    def hook(core):
        p = c.reg(core, 'r11')
        if given[0]:
            x, y, side = given[0]
            c.write(follow.RECTS, struct.pack('<4i', x - 16, y - 16, x + 16, y + 16))
            c.write(CODE, struct.pack('<H', side))
        seen.append([struct.unpack('<4i', c.read(p - 0x3c, 16))[::-1], struct.unpack('<4i', c.read(follow.RECTS, 16))])
    drawn = lambda core: seen and seen[-1].append(struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))[::-1])
    stops = {RESULT: lambda core: fill(c, core), HOOK: hook, DRAWN: drawn}
    def press(title):
        del seen[:]
        c.half_press(); f.show(frames, 900, extra=stops)
        if title:
            c.screenshot(f'{name}-{title}')
        c.half_press(False); f.show(frames, 400, extra=stops)
        s = seen[-1] if seen else None
        print(shape, title, 'picture shape', c.read(0x1c75c0c, 1)[0], s and f'firmware x, y, w, h {s[0]} area {s[1]} drawn {s[2:]}', c.b.failure() or '', flush=True)
    for title, *g in [(str(n), 200, 280, n) for n in (0, 24, 33, 60, 120)] + [('corner', 12, 70, 120), ('corner-2', 628, 410, 120), ('24-again', 200, 280, 24)]:
        given[0] = g
        press(title)
    given[0] = None
    c.write(CODE, bytes(2))
    for x, y in (6, 3), (3, 2), (10, 4), (4, 5):                # where the follower itself starts on this focus point
        for k in (0, 1):
            c.write(camera.SETTINGS + k * camera.SETTINGS_LEN + 4, struct.pack('<2I', x, y))
        press(f'point-{x}-{y}')

def memory(frames):
    """work/emu-out/square/memory.bin: fp and sp at HOOK, then the first 64 MB."""
    os.makedirs(OUT, exist_ok=True)
    camera.Camera.area_mode = watch.choose_tracking
    f = follow.Follow(levels=False)
    c, kept = f.c, []
    def hook(core):
        if not kept:
            kept.append([c.reg(core, 'r11'), c.reg(core, 'sp')])
            with open(os.path.join(OUT, 'memory.bin'), 'wb') as o:
                o.write(struct.pack('<2I', *kept[0]))
                for a in range(0, 0x4000000, 0x100000):
                    o.write(bytes(c.read(a, 0x100000)))
    stops = {RESULT: lambda core: fill(c, core), HOOK: hook}
    f.show(frames, 1000, extra=stops)
    c.half_press(); f.show(frames, 900, extra=stops)
    print('fp, sp', kept, 'failure:', c.b.failure())

def same():
    import numpy as np
    a, b = (pickle.load(open(os.path.join(OUT, n + '.modes'), 'rb')) for n in ('stock', 'square'))
    for name in a:
        for (out, w, h, p), (_, w2, h2, q) in zip(a[name], b[name]):
            p, q = (np.frombuffer(zlib.decompress(z), np.uint8).reshape(-1, w, 4)[..., :3] for z in (p, q))
            y, x = np.nonzero((p != q).any(-1))
            print(f'{name:20} {out} {w}x{h}', 'the same' if not len(x) else f'{len(x)} pixels differ, x {x.min()}-{x.max()}, y {y.min()}-{y.max()}')

def main(what, name='', *a):
    if what == 'same':
        return same()
    if what == 'memory':
        return memory(follow.pictures(os.path.join(camera.ROOT, 'work', 'emu-py', 'frames', 'fern-still'))[:1])
    if what == 'sizes':
        return sizes(name, a[0], follow.pictures(a[a.index('--frames') + 1])[:1])
    if what == 'modes':
        return modes(name, follow.pictures(a[a.index('--frames') + 1])[:1])
    assert what in ('stock', 'one', 'square', 'lag'), what
    if what == 'lag':
        return lag(name, a[0])
    value = lambda flag, default=None: a[a.index(flag) + 1] if flag in a else default
    os.makedirs(OUT, exist_ok=True)
    frames, camera.Camera.area_mode = follow.pictures(value('--frames')), watch.choose_tracking
    f, log, frames_kept = follow.Follow('--arm' in a, levels=False), [], []
    c = f.c
    if what != 'stock':
        c.write(c.word(camera.CONFIGURATION) + ONE, b'\1')
    if what == 'square':
        patch(c)
    def send(core):
        m = c.reg(core, 'r1')
        log.append(('sent', round(c.ms - start), c.read(m + 0x28, 1)[0], struct.unpack('<2i', c.read(m + 0x2c, 8))))
    def drawn(core):
        h, w, y, x = struct.unpack('<4i', c.read(c.reg(core, 'r11') - 0x3c, 16))
        r = struct.unpack('<4i', c.read(follow.RECTS, 16))
        log.append(('drawn', round(c.ms - start), (x + w / 2, y + h / 2), watch.place((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, 720, 480), f.picture))
    seen = lambda name: lambda core: log.append((name, round(c.ms - start)))
    stops = {RESULT: lambda core: fill(c, core, '--none' in a), SEND: send, DRAWN: drawn, FOLLOWED: seen('moved'), SUBMIT: seen('submit'), SHOWN: seen('shown')}
    if '--held' in a:                       # after each search the area is put on the subject
        with open(os.path.join(value('--frames'), 'true.json')) as o:
            true = json.load(o)
        def message(core):
            if (c.reg(core, 'r0'), c.word(c.reg(core, 'r1'), 'H')) == (0x50, follow.RESULT) and f.now:
                x, y = (round(v) for v in true[f.now['k']])
                c.write(follow.RECTS, struct.pack('<4i', x - 16, y - 16, x + 16, y + 16))
            f._send(core)
        def point(core):                    # and its focus point: 13 x 7, 50 pixels apart on the screen
            log.append(('moved', round(c.ms - start)))
            if f.now:
                x, y = watch.place(*true[f.now['k']], 720, 480)
                c.write(c.word(POINT), struct.pack('<2i', 6 + round((x - 360) / 50), 3 + round((y - 240) / 50)))
        f.stops[follow.SEND], stops[FOLLOWED] = message, point
    f.show(frames[:1], 500)
    start = c.ms
    c.half_press()
    f.show(frames[:1], float(value('--late', 700)), extra=stops)
    if '--record' in a:
        def keep(shots, n):                 # the turn and 0.4 s after it, frame by frame
            for k in range(n):
                log.append(('set', round(c.ms - start), min(k, len(shots) - 1)))
                f.show(shots, 1000 / 60, at=min(k, len(shots) - 1), extra=stops)
                _, _, w, h, rgba = next(iter(c.b.display_frames()))
                rgb = bytearray(w * h * 3)
                for j in range(3):
                    rgb[j::3] = rgba[j::4]
                frames_kept.append(zlib.compress(bytes(rgb), 1))
                if n > 30 and 0 <= k < 30 and k % 3 == 0:
                    c.screenshot(f'square/{name}-{k:02}')
            return w, h
        keep(frames[:1], 20)
        size = keep(frames, len(frames) + 25)
        with open(os.path.join(OUT, name + '.record'), 'wb') as o:
            pickle.dump((*size, frames_kept), o)
        with open(os.path.join(OUT, name + '.json'), 'w') as o:
            json.dump(log + [('followed', round(e['ms'] - start), round(e['done'] - start), e['k'], e['rect']) for e in f.log if 'done' in e], o)
        return print(name, len(frames_kept), 'frames; follower at the end', c.word(follow.RECTS), 'lost', c.word(follow.FOLLOWER + 0x20c), '; failure:', c.b.failure())
    c.screenshot(f'square/{name}-0')
    ms, n = 1000 / 60 * len(frames), 4
    for k in range(n):
        f.show(frames, ms / n, at=round(k * len(frames) / n), extra=stops)
        c.screenshot(f'square/{name}-{k + 1}')
    f.show(frames[-1:], 600, extra=stops)
    c.screenshot(f'square/{name}-{n + 1}')
    with open(os.path.join(OUT, name + '.json'), 'w') as o:
        json.dump(log, o)
    for e in log:
        if e[0] == 'drawn':
            print(f'{e[1]:5} ms, picture {e[4]:3}: box at {e[2][0]:.0f} {e[2][1]:.0f}, follower {e[3][0]:.0f} {e[3][1]:.0f}')
    print('failure:', c.b.failure())

if __name__ == '__main__':
    main(*sys.argv[1:])
