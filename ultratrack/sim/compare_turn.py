#!/usr/bin/env python3
"""Turns made from a wide still (ultratrack/sim/turn.py) against full renders of the same sequence.

  work/venv/bin/python -I ultratrack/sim/compare_turn.py          # every full outdoor render in the cache
  work/venv/bin/python -I ultratrack/sim/compare_turn.py --exact  # two short full renders without hand movement (rendered if missing)

shift: mean and largest distance in pixels between the subject in both images beyond the difference of their truths,
from the best match of a 121 x 61 patch; diff: mean absolute difference in 8-bit levels, without noise. With hand
movement the full render also has parallax. Outcomes per noise seed, factory follower.
"""
import argparse, dataclasses, glob, json, os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, scene3d
import recompose as rc
from scene3d import judge, load, turned

HALF = (30, 60)         # rows, columns of the patch
REACH = 4

def shift(a, b, ta, tb):
    """How much farther the subject lies from its truth in b than in a, pixels (x, y)."""
    pick = lambda img, t, dy=0, dx=0: img[int(t['y']) + dy - HALF[0]:int(t['y']) + dy + HALF[0] + 1, int(t['x']) + dx - HALF[1]:int(t['x']) + dx + HALF[1] + 1]
    ref = pick(a, ta).astype(float)
    grid = np.array([[np.mean((pick(b, tb, dy, dx) - ref) ** 2) for dx in range(-REACH, REACH + 1)] for dy in range(-REACH, REACH + 1)])
    j, i = np.unravel_index(grid.argmin(), grid.shape)
    if not (0 < i < 2 * REACH and 0 < j < 2 * REACH):
        return float('nan'), float('nan')
    top = lambda l, m, r: 0.5 * (l - r) / (l - 2 * m + r)      # vertex of the parabola
    dx, dy = i - REACH + top(*grid[j, i - 1:i + 2]), j - REACH + top(*grid[j - 1:j + 2, i])
    frac = lambda k: (tb[k] - int(tb[k])) - (ta[k] - int(ta[k]))
    return dx - frac('x'), dy - frac('y')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--exact', action='store_true')
    a = ap.parse_args()
    if a.exact:
        ps = [rc.Params('outdoor', speed=v, fps=60.0, exposure=1 / 500, hand=0.0, diagonal=d, samples=8, subject=s)
              for s, v, d in (('flowers', 240.0, True), ('fern', 360.0, False))]
        scene3d.render(ps)
    else:
        ps = []
        for f in sorted(glob.glob(os.path.join(scene3d.CACHE, 'outdoor-*', 'truth.json'))):
            with open(f) as h:
                p = rc.Params(**json.load(h)['params'])
            if not p.mask and p.hand and scene3d.folder(p) == os.path.dirname(f):
                ps.append(p)
    print('subject deg/s dir  phase | shift mean max | diff | 60 fps full / turn | 30 fps full / turn')
    differ = total = 0
    for p in sorted(ps, key=lambda p: (p.subject, p.speed, p.diagonal, p.phase)):
        q = dataclasses.replace(p, hand=0.0, samples=32)
        fa, fb = load(scene3d.folder(p), 0), turned(q, 0)
        t = lambda f: dict(x=f.x, y=f.y)
        inside = [k for k, (x, y) in enumerate(zip(fa, fb)) if min(x.x, y.x) > HALF[1] + REACH + 1 and min(x.y, y.y) > 27 + HALF[0] + REACH + 1]
        d = [np.hypot(*shift(fa[k].image[..., 0], fb[k].image[..., 0], t(fa[k]), t(fb[k]))) for k in inside]
        diff = np.mean([np.abs(x.image[27:453, :, 0].astype(int) - y.image[27:453, :, 0]).mean() for x, y in zip(fa, fb)])
        cells = []
        for step in (1, 2):
            pairs = [[judge(g, {})[0] for g in (load(scene3d.folder(p), 2.0, seed, step, k), turned(q, 2.0, seed, step, k))]
                     for k in range(step) for seed in range(3)]
            count = lambda names: ' '.join(f'{names.count(n)} {n}' for n in ('kept', 'back', 'slip', 'lost', 'drift') if n in names)
            differ += sum(x != y for x, y in pairs)
            total += len(pairs)
            cells.append(f'{count([x for x, _ in pairs])} / {count([y for _, y in pairs])}{" <<" if any(x != y for x, y in pairs) else ""}')
        print(f'{p.subject:7} {p.speed:5g} {"diag" if p.diagonal else "hor":4} {p.phase:5.2f} | {np.nanmean(d):5.2f} {np.nanmax(d):5.2f} | {diff:4.1f} | {cells[0]} | {cells[1]}', flush=True)
    print(f'{differ} of {total} runs end differently')

if __name__ == '__main__':
    main()
