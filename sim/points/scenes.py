#!/usr/bin/env python3
"""How much detail of the subject and of the background is in each focus point while a short search runs, in the busy scenes of sharp_scenes.Life.

  scenes.py FOLDER FIRST LAST [CASE ...]        seeds FIRST to LAST - 1, one file each; JOBS processes. CASE: busy (without one), or one of size_scenes.py, as far:4: goes away, calm, the same
                                                side towards the camera; asked only once it is there

UltraTrack follows as in the camera. Asks: with the square at the side, up to SURE of them while the tracker is sure and OTHER while it is not, at least 700 ms apart, whatever the subject does:
none has a reason. For each: 25 points of the window, 5 pictures of the scan; sums of |brightness - its right neighbour| over the pixels that show the subject, and over the others."""
import multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'rebuild'), os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scene')]
import anchor, size_scenes as sc, sharp_scenes as ss

SURE, OTHER, APART = 6, 2, 700
FIRST, STEP = 124, 18.3                                 # ms from the ask to the first picture, from one to the next: as in the emulator; the camera itself is taken to be faster

def window(x, y):
    """The point under the square, and the window's middle, which the original keeps 2 from the edge."""
    c, r = int((10 * x - 288) // 448), int((10 * y - 832) // 448)
    return c, r, min(max(c, 2), 10), min(max(r, 2), 4)

def detail(s, t, cc, cr):
    """Of the scene all in focus: sums for the 25 points, of the subject and of the rest; how much of each is the subject."""
    disc, back = sc.disc, s.back
    sc.disc = lambda focus, d: 0.
    try:
        s.back = s.sharp
        img = s.render(t) @ (.299, .587, .114)
        s.back = np.zeros_like(s.sharp); none = s.render(t)[..., 0]
        s.back = np.full_like(s.sharp, 255); full = s.render(t)[..., 0]
    finally:
        sc.disc, s.back = disc, back
    alpha = 1 - (full - none) / (255 * s.light(t))
    edge = np.abs(np.diff(img, axis=1))
    on = np.maximum(alpha[:, 1:], alpha[:, :-1]) > .1
    out = np.zeros((3, 25))
    for k in range(25):
        x, y = 28.8 + 44.8 * (cc - 2 + k % 5), 83.2 + 44.8 * (cr - 2 + k // 5)
        a = slice(round(y), round(y + 44.8)), slice(round(x), round(x + 44.8))
        out[:, k] = edge[a][on[a]].sum(), edge[a][~on[a]].sum(), on[a].mean()
    return out

def scene(case, seed):
    return ss.Life(seed) if case == 'busy' else ss.Scene(case, seed)

def named(folder, case, seed):
    return os.path.join(folder, f"points-{'' if case == 'busy' else case.replace(':', '') + '-'}{seed}.npz")

def turned(s, t):
    """Degrees that the subject has turned from 1.5 s before the ask to the end of the scan, at the most."""
    a = [s.yaw(u) for u in np.arange(t - 1500, t + 250, 50)]
    return max(a) - min(a)

def run(a):
    folder, case, seed = a
    name = named(folder, case, seed)
    if os.path.exists(name):
        return seed
    s = scene(case, seed)
    rng, tracker, rows, sums, last, count = np.random.default_rng((seed, 77)) if case != 'busy' else s.dice, None, [], [], -1e9, [0, 0]
    for t in np.arange(0, s.end - 400, sc.DT):
        p = s.picture(t)
        if tracker is None:
            x, y = s.where(t)
            w = s.parts[-1].axes[0] * sc.FOCAL / s.d0 * .4
            tracker = anchor.Tracker((int(round(x + rng.uniform(-w, w))), int(round(y + rng.uniform(-w, w)))))
        r = tracker.step(p, int(round(t)))
        x, y = tracker.px / 16, tracker.py / 16
        c, row, cc, cr = window(x, y)
        sure = r.state == anchor.LOCKED
        if t < (s.rest + 700 if case == 'busy' else s.go + s.takes) or t < last + APART or 3 <= c <= 9 or not (0 <= c <= 12 and 0 <= row <= 6) or count[sure] >= (OTHER, SURE)[sure]:
            continue
        last = t; count[sure] += 1
        wx, wy = s.where(t)
        d = s.distance(t)
        rows.append((seed, t, sure, x, y, np.hypot(x - wx, y - wy), d, s.d0, 5 * (row - cr + 2) + c - cc + 2, 2 * s.parts[-1].axes[0] * sc.FOCAL / d, s.aim[1] > 0, getattr(s, 'stops', 0), getattr(s, 'moves', 0)))
        sums.append([detail(s, t + FIRST + STEP * i, cc, cr) for i in range(5)])
    np.savez(name, rows=np.array(rows, float).reshape(-1, 13), sums=np.array(sums, np.float32).reshape(-1, 5, 3, 25))
    return seed

if __name__ == '__main__':
    folder, first, last = sys.argv[1], *map(int, sys.argv[2:4])
    os.makedirs(folder, exist_ok=True)
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        for n in pool.imap_unordered(run, [(folder, c, n) for c in sys.argv[4:] or ['busy'] for n in range(first, last)], 1):
            print(n, end=' ', flush=True)
