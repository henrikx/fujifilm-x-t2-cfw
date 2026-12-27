#!/usr/bin/env python3
"""See what the follower does on the camera's own screen: a screenshot for every picture the follower gets.

  emulator/python.sh emulator/watch.py run NAME [--arm] --frames DIR [--ms N] [--hold MS]     work/emu-out/watch/NAME.pkl
  work/venv/bin/python -I emulator/watch.py draw NAME DIR                         work/emu-out/watch/NAME/00.png ... and NAME.png (all in one)

Yellow box: the follower's area (green while it finds the subject, red while it does not). White cross: where the subject really is,
from true.json of DIR. Both belong to the same picture. Drawn by us, not by the firmware.
"""
import json, os, pickle, struct, subprocess, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'work', 'emu-out', 'watch')
sys.path.insert(0, HERE)
import follow

BAND = 27                               # rows of the 640x480 working picture above a 3:2 picture
GREEN, RED, WHITE = (40, 230, 60), (255, 40, 40), (255, 255, 255)

def choose_tracking(c):
    """AF MODE, WIDE/TRACKING in the camera's own menu, from the shooting screen with SINGLE POINT set. Writing the setting into memory
    (Camera.area_mode) starts the follower too, but the screen stays in single point."""
    for name in ('menu', 'left', 'down', 'right', 'down', 'right', 'down', 'down', 'menu', 'back', 'back'):
        c.key(name)
        c.run(150)
        c.key(name, False)
        c.run(700)
    c.run(1500)

class Watch(follow.Follow):
    def _send(s, core):
        n = len(s.log)
        super()._send(core)
        if len(s.log) > n:
            output, _, w, h, rgba = next(iter(s.c.b.display_frames()))
            s.now['screen'] = w, h, bytes(rgba)

def place(x, y, w, h):
    """Working picture (640x480 with bands) -> screen that shows the 3:2 picture in full."""
    return x * w / 640, (y - BAND) * h / (480 - 2 * BAND)

def draw(e, true):
    import numpy as np
    w, h, rgba = e['screen']
    a = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)[..., :3].copy()
    def bar(x0, y0, x1, y1, colour):
        x0, x1 = (int(min(max(v, 0), w)) for v in (x0, x1))
        y0, y1 = (int(min(max(v, 0), h)) for v in (y0, y1))
        a[y0:y1, x0:x1] = colour
    def cross(x, y, r, t, colour):
        bar(x - r, y - t, x + r, y + t, colour); bar(x - t, y - r, x + t, y + r, colour)
    x, y = place(*true, w, h)
    cross(x, y, 16, 3, (0, 0, 0)); cross(x, y, 15, 1.5, WHITE)
    if 'rect' in e:
        (x0, y0), (x1, y1) = place(*e['rect'][:2], w, h), place(*e['rect'][2:], w, h)
        for t, c in ((5, (0, 0, 0)), (4, RED if e['lost'] else GREEN)):
            for b in ((x0 - t, y0 - t, x1 + t, y0), (x0 - t, y1, x1 + t, y1 + t), (x0 - t, y0, x0, y1), (x1, y0, x1 + t, y1)):
                bar(*b, c)
    return a

def png(a):
    h, w, _ = a.shape
    chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + r.tobytes() for r in a))) + chunk(b'IEND', b'')

def main(what, name, *a):
    os.makedirs(OUT, exist_ok=True)
    file = os.path.join(OUT, name + '.pkl')
    if what == 'run':
        value = lambda flag, default=None: a[a.index(flag) + 1] if flag in a else default
        import camera
        camera.Camera.area_mode = choose_tracking
        f, frames = Watch('--arm' in a, levels=False), follow.pictures(value('--frames'))
        print('AF area mode', f.c.read(camera.SETTINGS + 0xa5, 1)[0], '(5: Wide/Tracking)')
        f.show(frames[:1], 500)
        f.c.half_press()
        f.show(frames[:1], float(value('--hold', 400)))         # from the half press to the turn
        f.show(frames, float(value('--ms', 1500)))
        with open(file, 'wb') as o:
            pickle.dump(f.log, o)
        return print(len(f.log), 'pictures', f.c.b.failure())
    import numpy as np
    with open(file, 'rb') as o:
        log = [e for e in pickle.load(o) if 'screen' in e and 'rect' in e]
    with open(os.path.join(a[0], 'true.json')) as o:
        true = json.load(o)
    os.makedirs(os.path.join(OUT, name), exist_ok=True)
    shots = []
    for i, e in enumerate(log):
        shots.append(draw(e, true[e['k']]))
        with open(os.path.join(OUT, name, f'{i:02}.png'), 'wb') as o:
            o.write(png(shots[-1]))
    small = [s[::2, ::2] for s in shots]
    small += [np.zeros_like(small[0])] * (-len(small) % 4)
    with open(os.path.join(OUT, name + '.png'), 'wb') as o:
        o.write(png(np.concatenate([np.concatenate(small[i:i + 4], 1) for i in range(0, len(small), 4)])))
    for i, e in enumerate(log):
        print(i, round(e['ms']), 'picture', e['k'], 'area', round((e['rect'][0] + e['rect'][2]) / 2), 'subject', round(true[e['k']][0]), 'lost', e['lost'])

if __name__ == '__main__':
    main(*sys.argv[1:])
