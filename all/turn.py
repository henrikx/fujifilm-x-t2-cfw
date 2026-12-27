#!/usr/bin/env python3
"""A turn with a rendered subject, started from the memory card with all patches in it, or the original firmware. In the emulator's container:

  emulator/python.sh all/turn.py card|stock NAME FRAMES       FRAMES: folder with 000.bmp ... (60 per second) and true.json (the subject, 640x480)

Prints every picture the follower got: the subject and the follower's area. Pictures: work/emu-out/turn/NAME-*.png. Then
  work/venv/bin/python all/turn.py sheet NAME ...    one picture of them, a row for each NAME: the follower's area drawn by us, green, or dashed red
  while the subject is lost and the place is only held; the subject a white cross. A legend below says so (needs magick)
"""
import collections, hashlib, json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('emulator', 'card', 'all', 'ultratrack/sim')]
import struct, subprocess, zlib
import numpy as np
import camera, follow, watch

TRACKED, CHOOSE, RECORDS = 0x18ae190, 0x18b14d4, 0x1b569b4        # behind the tracker with our hook; the choice of the focus point; the ring of records

class Turn(follow.Follow):
    def __init__(s, true):
        s.true, s.base = true, {}
        super().__init__(levels=False)

    def _send(s, core):
        """The start is put on the subject: a focus point need not lie on it."""
        c, m = s.c, s.c.reg(core, 'r1')
        if (c.reg(core, 'r0'), c.word(m, 'H')) == (0x50, follow.FRAME) and c.read(c.word(m + 8), 1) == b'\1':
            c.write(c.word(m + 8) + 0x48, struct.pack('<2i', *(int(v) for v in s.true[s.picture])))
        super()._send(core)

class FromCard(Turn):
    def __init__(s, true):
        import files, try_card
        image = files.read('ffboot.bin')
        print('build:', os.path.basename(os.path.normpath(files.BUILT)), hashlib.sha256(image).hexdigest()[:16], flush=True)
        start = try_card.Start(image)
        start.run(16500)
        s.start, s.c, s.true, s.levels, s.log, s.now, s.sent, s.sym = start, start.c, true, False, [], None, {}, {}
        s.records, s.choices = collections.Counter(), 0
        s.stops = {follow.SEND: s._send, follow.SEARCH: s._search, TRACKED: s._tracked, CHOOSE: s._chooses}
        s.at_hooks, s.uneven = collections.Counter(), set()         # {address: calls} of our code, and those where the stack is no multiple of 8
        for at in files.FOLLOWER:
            s.stops[at] = lambda core, at=at, then=s.stops.get(at): (s._called(core, at), then and then(core))
        s.c.area_mode()

    def _called(s, core, at):
        s.at_hooks[at] += 1
        if s.c.reg(core, 'sp') % 8:
            s.uneven.add(hex(at))

    def _tracked(s, core):
        """A record of the AF task is done: (kind of request, area mode, points, +0x158c)."""
        at = RECORDS + s.c.word(0x1b569aa, 'H') % 100 * 0x159c
        s.records[tuple(s.c.word(at + k, 'B') for k in (4, 9, 10, 0x158c))] += 1

    def _chooses(s, core):
        s.choices += 1

def main(what, name, folder):
    camera.Camera.area_mode = watch.choose_tracking
    os.makedirs(os.path.join(ROOT, 'work', 'emu-out', 'turn'), exist_ok=True)
    with open(os.path.join(folder, 'true.json')) as o:
        true = json.load(o)
    frames = follow.pictures(folder)
    f = {'card': FromCard, 'stock': Turn}[what](true)
    f.show(frames[:1], 500)
    f.c.half_press()
    f.show(frames[:1], 700)
    n, shots = 4, []
    def shot(k):
        f.c.screenshot(f'turn/{name}-{k}')
        e = [e for e in f.log if 'done' in e][-1]
        shots.append((k, f.picture, e['rect'], e['lost'] > 0 or e['score'] >= 10_000_000))
    shot(0)
    for k in range(n):
        f.show(frames, len(frames) / .06 / n, at=round(k * len(frames) / n))
        shot(k + 1)
    f.show(frames, 800, at=len(frames) - 1)
    shot('end')
    with open(os.path.join(ROOT, 'work', 'emu-out', 'turn', name + '.json'), 'w') as o:
        json.dump([(k, true[n], rect, lost) for k, n, rect, lost in shots], o)
    for e in f.log:
        if 'done' in e:
            x, y = (e['rect'][0] + e['rect'][2]) / 2, (e['rect'][1] + e['rect'][3]) / 2
            print(f'{e["ms"] - f.log[0]["ms"]:6.0f} ms, picture {e["k"]:3}: subject {true[e["k"]][0]:4.0f} {true[e["k"]][1]:4.0f}, area {x:4.0f} {y:4.0f}, beside {max(abs(x - true[e["k"]][0]), abs(y - true[e["k"]][1])):4.0f}, score {e["score"]}, lost {e["lost"]}, {e["done"] - e["ms"]:.0f} ms')
    if what == 'card':
        print('records of the AF task (request, area mode, points, phase detection goes on):', dict(f.records), 'choices', f.choices)
        print('stack at our hooks:', 'NOT a multiple of 8 at ' + ' '.join(sorted(f.uneven)) if f.uneven else 'a multiple of 8,', 'calls', {hex(a): n for a, n in sorted(f.at_hooks.items())})
    f.c.half_press(False)
    f.show(frames[-1:], 300)
    print('failure:', f.c.b.failure(), *(('flash commands', len(f.start.flash()[1])) if what == 'card' else ()))

def square(a, rect, lost):
    """The follower's area in picture a, 640x480 coordinates."""
    h, w = a.shape[:2]
    (x0, y0), (x1, y1) = watch.place(*rect[:2], w, h), watch.place(*rect[2:], w, h)
    for t, colour in (5, (0, 0, 0)), (4, watch.RED if lost else watch.GREEN):
        for left, top, right, bottom in (x0 - t, y0 - t, x1 + t, y0), (x0 - t, y1, x1 + t, y1 + t), (x0 - t, y0 - t, x0, y1 + t), (x1, y0 - t, x1 + t, y1 + t):
            left, right = (int(min(max(v, 0), w)) for v in (left, right))
            top, bottom = (int(min(max(v, 0), h)) for v in (top, bottom))
            y, x = np.mgrid[top:bottom, left:right]
            on = (x + y) // 8 % 2 == 0 if lost else np.ones(x.shape, bool)
            a[top:bottom, left:right][on] = colour

def legend(width):
    """What the marks mean, as a strip of the sheet."""
    strip = np.full((40, width, 3), 32, np.uint8)
    def words(x, text):
        d = subprocess.run(['magick', '-size', '330x24', '-background', '#202020', '-fill', 'white', '-gravity', 'west', '-pointsize', '15', 'label:' + text, '-depth', '8', 'rgb:-'], capture_output=True, check=True).stdout
        strip[8:32, x:x + 330] = np.frombuffer(d, np.uint8).reshape(24, 330, 3)
    for x, lost, text in (14, False, 'green: the camera reports it found'), (384, True, 'dashed red: lost, the last place is held'):
        big = np.full((80, 80, 3), 32, np.uint8)
        square(big, [v * k for v, k in zip((16, 16, 64, 64), (640 / 80, 480 / 80) * 2)], lost)
        strip[:, x:x + 40] = big[::2, ::2]
        words(x + 46, text)
    strip[18:22, 768:792] = strip[8:32, 778:782] = watch.WHITE
    words(802, 'white cross: where the subject is')
    return strip

def sheet(*names):
    folder, rows = os.path.join(ROOT, 'work', 'emu-out', 'turn'), []
    for name in names:
        with open(os.path.join(folder, name + '.json')) as o:
            shots = json.load(o)
        row = []
        for k, true, rect, *lost in (shots[0], shots[1], shots[2], shots[-1]):
            d = open(os.path.join(folder, f'{name}-{k}.png'), 'rb').read()
            w, h, channels, i, z = *struct.unpack('>2I', d[16:24]), {2: 3, 6: 4}[d[25]], 8, b''
            while i < len(d):                       # as camera.py writes them: no filters
                size = struct.unpack('>I', d[i:i + 4])[0]
                z += d[i + 8:i + 8 + size] if d[i + 4:i + 8] == b'IDAT' else b''
                i += 12 + size
            a = np.frombuffer(zlib.decompress(z), np.uint8).reshape(h, 1 + w * channels)[:, 1:].reshape(h, w, channels)[..., :3]
            a = np.dstack([a, np.full((h, w), 255, np.uint8)])
            a = watch.draw({'screen': (w, h, a.tobytes())}, true)
            square(a, rect, lost and lost[0])
            row.append(a[::2, ::2])
        rows.append(np.hstack(row))
    with open(os.path.join(folder, 'sheet.png'), 'wb') as o:
        o.write(watch.png(np.vstack(rows + [legend(rows[0].shape[1])])))

if __name__ == '__main__':
    sheet(*sys.argv[2:]) if sys.argv[1] == 'sheet' else main(*sys.argv[1:])
