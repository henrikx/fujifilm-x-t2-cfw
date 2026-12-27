#!/usr/bin/env python3
"""One run of UltraTrack frame by frame, to see why it lost the subject.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/ultra_frames.py CASE SEED [FROM-TO] [--bad]      # cases as in ultra.py; --bad: only wrong and waiting frames

Per frame: how far off, state, how clear the scene's movement is, the place the scene expects (from the subject), its own speed, then each place
that was looked at: total:first/recent look@place from the subject (256 = as unlike as chance).
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import anchor, bench, ultra

def main():
    bad, (case, seed, *span) = '--bad' in sys.argv, [a for a in sys.argv[1:] if a != '--bad']
    first, last = map(int, span[0].split('-')) if span else (0, 9999)
    case, _, press = case.partition('+')
    sc, tried = ultra.scene(case, int(seed)), []
    start = np.add(sc['start'], bench.press_beside(int(seed)) if press else 0)
    t = anchor.Tracker(tuple(map(int, start)), band=int(sc['band']))
    look = t.look_around
    t.look_around = lambda *a: tried.append(look(*a)) or tried[-1]
    for k, (time, x, y, size, visible) in enumerate(sc['truth'][:last + 1]):
        tried.clear()
        r = t.step(ultra.levels(sc, k), int(time))
        off, seen = np.hypot(r.x - x, r.y - y), r.state == anchor.LOCKED
        if k == 0:
            print(f'size {size:.0f}, pressed {start[0] - x:.0f},{start[1] - y:.0f} beside; spot {t.blob.r}, tones {t.tones.r}, contrast {t.first.scale}')
        elif k >= first and (not bad or (seen and off > min(20, size / 2)) or (visible and not seen)):
            print(f'{k:3} {time:5.0f} {"" if visible else "covered "}off {off:5.1f} {anchor.STATES[r.state]:9} q {getattr(t.scene, "quality", 0):4} scene {t.ex / 16 - x:.0f},{t.ey / 16 - y:.0f} '
                  f'speed {t.vx / 16:.1f},{t.vy / 16:.1f} |', *(f'{a}:{b}/{c}@{u / 16 - x:.0f},{v / 16 - y:.0f}' for a, b, c, u, v in tried))

if __name__ == '__main__':
    main()
