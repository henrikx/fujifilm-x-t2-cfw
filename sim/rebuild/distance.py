#!/usr/bin/env python3
"""The subject's distance changes during a press: does UltraTrack know it again, and is it on the right place?

  distance.py [--more] [CASE ...]      CASE: walk|move:FACTOR:MS:BLUR, default: all of CASES. --more: every run

walk: real photographs (photos.py), the camera goes nearer or away, all of the picture gets larger or smaller. move: a drawn subject comes or goes before a background
that stays (worlds.py). FACTOR: size at the end, 1: control; MS: how long it takes; BLUR: pixels of 640, until the focus is there: at most in the middle of the
change, gone 300 ms after it. Then held for 2 s. Told: seen (green) in the last second, and beside the subject at the end.
"""
import multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
import anchor, bench, photos, worlds
from chase import Frame

DT, START, HOLD = 1000 / 30, 400, 2000
CASES = [f'{how}:{f}:{ms}:{b}' for how in ('walk', 'move') for f, ms, b in
         ((1, 1000, 0), (1, 1000, 4), (1.3, 1000, 0), (1.3, 1000, 4), (.77, 1000, 4), (1.6, 1500, 0), (1.6, 1500, 4), (.62, 1500, 4), (2, 2000, 4), (.5, 2000, 4), (1.6, 500, 4), (.62, 500, 4))]
SUBJECTS = [(name, k) for name, s in {**photos.FIRST, **photos.THIRD}.items() for k in range(0, len(s), 3)]

class Walk(photos.Photo):
    def frame_at(s, t, factor):
        kept, photos.FOCAL = photos.FOCAL, photos.FOCAL * factor         # a longer lens for a shorter way: the picture was taken from one place
        try:
            return s.frame(t)
        finally:
            photos.FOCAL = kept

def blurred(a, sigma):
    r = int(3 * sigma) + 1
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma)).astype(np.float32)
    k /= k.sum()
    a = np.asarray(a, np.float32)
    for axis in 0, 1:
        b = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(a.ndim)], 'edge')
        n = a.shape[axis]
        a = sum(w * b.take(np.arange(i, i + n), axis) for i, w in enumerate(k))
    return a

def frames(case, number):
    how, factor, ms, blur = case.split(':')
    factor, ms, blur = float(factor), float(ms), float(blur)
    size = lambda t: factor ** float(np.clip((t - START) / ms, 0, 1))
    soft = lambda t: blur * float(np.interp(t, (START, START + ms / 2, START + ms, START + ms + 300), (0, 1, 1, 0)))
    rng = np.random.default_rng((number, 41))
    cam, roll = bench.with_tremor((number, 'distance').__repr__(), bench.tremble(rng, 1))
    if how == 'walk':
        name, k = SUBJECTS[number % len(SUBJECTS)]
        w = Walk(name, k, number, cam, (320, 240), roll)
        take = lambda t: w.frame_at(t, size(t))
    else:
        w = worlds.World(number, ('plain', 'hard')[number % 2], cam, size=(40, 80, 120)[number % 3], grow=size, breathe=0, roll=roll)
        take = w.frame
    for t in np.arange(0, START + ms + HOLD, DT):
        f = take(t)
        if soft(t) > .1:
            f = Frame(np.clip(blurred(f.image, soft(t)) + .5, 0, 255).astype(np.uint8), f.time, f.x, f.y, f.size, f.visible)
        yield f, size(t)

def run(a):
    case, number = a
    tracker, seen, far, off, wrong = None, [], 0, 0, 0
    for f, factor in frames(case, number):
        if tracker is None:
            tracker = anchor.Tracker((int(round(f.x)), int(round(f.y))))
        r = tracker.step(f.image, f.time)
        green = r.state == anchor.LOCKED
        off = np.hypot(r.x - f.x, r.y - f.y)
        limit = max(16, f.size / 2 * (factor if case.startswith('walk') else 1))
        wrong += green and off > limit
        seen.append(green)
    last = seen[-30:]
    return case, number, float(np.mean(seen)), float(np.mean(last)), float(off), bool(off <= limit), int(wrong)

def main():
    args = [a for a in sys.argv[1:] if a != '--more']
    cases, many = args or CASES, int(os.environ.get('RUNS', 24))
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        out = pool.map(run, [(c, n) for c in cases for n in range(many)], 1)
    print('| case | green at the end | of it on the subject | place right at the end | green, mean | frames green on a wrong place |\n|---|---|---|---|---|---|')
    for c in cases:
        rows = [r for r in out if r[0] == c]
        green = [r for r in rows if r[3] > .5]
        print(f'| {c} | {len(green)} of {len(rows)} | {sum(r[5] for r in green)} | {sum(r[5] for r in rows)} | {np.mean([r[2] for r in rows]):.2f} | {sum(r[6] for r in rows)} |')
        if '--more' in sys.argv:
            for r in rows:
                print('   ', *r[1:])

if __name__ == '__main__':
    main()
