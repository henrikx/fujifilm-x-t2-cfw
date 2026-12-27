#!/usr/bin/env python3
"""How fast does the firmware change live view exposure when the scene changes brightness, before and during a half press?

  work/venv/bin/python -I emulator/exposure.py prepare      a picture and the same with a quarter of the light (work/emu-py/frames/light)
  emulator/python.sh emulator/exposure.py run               writes work/emu-out/exposure.json: the firmware's own exposure values for each live frame

The meter and the picture are the emulator's; the reaction to them is the firmware's code."""
import collections, json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
FOLDER = os.path.join(ROOT, 'work', 'emu-py', 'frames', 'light')
# two copies of the same code: one for the shooting screen, one that runs during a half press
FRAME = {0x1853b98: ('screen', 0x1df0574, 0x1df16d0), 0x1842d18: ('half press', 0x1cf7cc8, 0x1cf8098)}     # writes the new exposure to the sensor:
                                                # u32 state, step in the list, steps in the list, which list; the values in use from the program on
OTHER = 0x18428c0, 0x18538c8, 0x1843db4, 0x1846c4c, 0x1871b8c, 0x18428f4, 0x18427b8, 0x1845220, 0x1870334, 0x1873278

def prepare():
    import numpy as np
    os.makedirs(FOLDER, exist_ok=True)
    with open(os.path.join(FOLDER, '..', 'fern-f35-v120', '000.bmp'), 'rb') as f:
        b = f.read()
    x = np.frombuffer(b[54:], np.uint8) / 255
    x = np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
    for name, k in (('bright', 1), ('dark', 1 / 4)):
        y = x * k
        y = np.where(y <= .0031308, 12.92 * y, 1.055 * y ** (1 / 2.4) - .055)
        with open(os.path.join(FOLDER, name + '.bmp'), 'wb') as f:
            f.write(b[:54] + np.rint(y * 255).astype(np.uint8).tobytes())

def run():
    sys.path.insert(0, HERE)
    import follow
    f, log, calls = follow.Follow(), [], collections.Counter()
    pictures = {}
    for name in ('bright', 'dark'):
        with open(os.path.join(FOLDER, name + '.bmp'), 'rb') as g:
            pictures[name] = g.read()
    def frame(name, step, now):
        log.append({'ms': f.c.ms, 'case': f.case, 'path': name, 'state': struct.unpack('<4I', f.c.read(step, 16)), 'now': struct.unpack('<18h', f.c.read(now, 36))})
    stops = {a: lambda core, x=x: frame(*x) for a, x in FRAME.items()}
    stops |= {a: lambda core, a=a: calls.update([(f.case, hex(a))]) for a in OTHER}
    def show(name, ms, case):
        f.case = case
        n = len(f.log)
        f.show([pictures[name]], ms, extra=stops)
        for e in f.log[n:]:
            e['case'] = case
    show('bright', 3000, 'settle')
    for press in (False, True):
        if press:
            f.c.half_press()
            show('bright', 1500, 'press')
        for name in ('dark', 'bright'):
            show(name, 3000, f'to {name}, {"half press" if press else "no press"}')
    def mean(e):
        y = e['level'][160][160 * 2 * 8:160 * 2 * 112]
        return round((sum(y[::4]) + sum(y[1::4])) / (len(y) / 2), 1)
    pictures_seen = [(e['ms'], e['case'], mean(e)) for e in f.log if 'level' in e]
    with open(os.path.join(follow.OUT, 'exposure.json'), 'w') as g:
        json.dump({'frames': log, 'pictures': pictures_seen}, g)
    print(len(log), 'live frames', dict(calls))

if __name__ == '__main__':
    {'prepare': prepare, 'run': run}[sys.argv[1]]()
