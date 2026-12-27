#!/usr/bin/env python3
"""White after to and fro (ultratrack/docs/study/going-nearer.md), brought about often and cheaply: a drawn subject becomes larger or smaller, once or to and fro, while the lens is far off, and then it is sharp again.
Its size, place, light, speed, the blur and how long that lasts are drawn by the seed. In every fourth something else is there after the blur: green is wrong then.

  OPENBLAS_NUM_THREADS=1 nice work/venv/bin/python -I ultratrack/sim/rebuild/to_and_fro.py FILE FIRST LAST       seeds FIRST to LAST - 1; JOBS processes; results are added to FILE (json lines)
  OPENBLAS_NUM_THREADS=1 nice work/venv/bin/python -I ultratrack/sim/rebuild/to_and_fro.py show FILE [FILE ...]
  OPENBLAS_NUM_THREADS=1 nice work/venv/bin/python -I ultratrack/sim/rebuild/to_and_fro.py equal FIRST LAST      the camera code beside it, frame by frame; needs ultratrack/follow/build.sh
"""
import json, multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', '..', 'tests'), os.path.join(HERE, '..', '..', 'scene'), os.path.join(HERE, '..'), HERE]
import anchor, nearer, test_grown, ultra_arm
STILL, AFTER = 12, 110                          # frames before it begins, and sharp ones after it

def blurred(a, sigma, light, key):
    """The levels of the picture `a`, 320 wide, behind a blur of so many of its pixels and in another light."""
    a = nearer.soft(a.astype(np.float32), sigma)
    a = a * np.float32((light, 1, 1))
    a, levels = np.clip(a + np.random.default_rng(key).normal(0, 1.2, a.shape), 0, 255), {}
    for w in ultra_arm.WIDTHS:
        levels[w] = a.astype(np.uint8)
        a = (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
    return anchor.Pyramid.of(ultra_arm.as_camera(levels))

class Case:
    def __init__(s, seed):
        rng = np.random.default_rng((seed, 73))
        s.seed, s.other = seed, seed % 4 == 3
        s.to = float(np.exp(rng.uniform(np.log(1.35), np.log(2.6)))) ** (1 if seed & 1 ^ seed >> 2 & 1 else -1)
        s.half = float(rng.uniform(35, 85)) / (max(s.to, 1) ** .5)
        s.legs = int(rng.choice((1, 1, 2, 3)))                                          # 2: and back again
        s.leg, s.stay = int(rng.integers(12, 50)), int(rng.integers(0, 50))
        s.sigma, s.light = float(rng.uniform(4, 14)), float(np.exp(rng.uniform(-.35, .2)))
        s.at = np.array((rng.uniform(230, 410), rng.uniform(180, 300)))
        s.shake = np.cumsum(rng.normal(0, .25, (1000, 2)), 0)
        s.drift = rng.uniform(-.2, .2, 2)
        s.near = float(np.exp(rng.uniform(np.log(120), np.log(500))))                   # units of the lens from infinity: 3 to .7 m
        s.dt = int(rng.choice((17, 25, 33)))
        s.sharp = STILL + s.legs * s.leg + s.stay
        s.frames = s.sharp + AFTER

    def size(s, k):
        a = min(max(k - STILL, 0) / s.leg, s.legs)
        a = abs((a + 1) % 2 - 1)
        return 1 / (1 + (1 / s.to - 1) * a)

    def place(s, k):
        return s.at + s.shake[k] + s.drift * min(max(k - STILL, 0), s.legs * s.leg)

    def blur(s, k):
        return s.sigma * min(max(k - STILL, 0) / 8, max(s.sharp - k, 0) / 3, 1)

    def lens(s, k):
        """It stays behind where the subject goes, as far as this blur takes: nearer.py's blur()."""
        return round(s.near * s.size(k) - np.sign(s.to - 1) * s.blur(k) / .01165)

    def picture(s, k):
        light = s.light ** min(max(k - STILL, 0) / 40, 1)
        kept = test_grown.FRONT
        if s.other and k > STILL + 8:
            test_grown.FRONT = kept[::-1]                      # of the same size, but it looks different
        try:
            p = test_grown.picture(s.size(k), s.place(k), s.half, noise=0)
        finally:
            test_grown.FRONT = kept
        return blurred(p.level[320], s.blur(k), light, (s.seed, k))

def run(seed, tell=None):
    c, rng = Case(seed), np.random.default_rng((seed, 74))
    t, rows = anchor.Tracker(tuple(c.place(0))), []
    for k in range(c.frames):
        if (k * c.dt) // 33 != ((k - 1) * c.dt) // 33 and c.blur(k - 1) < 6:            # so far off the camera reads nothing
            t.read = getattr(t, 'read', (0, 0))[0] + 1, round(c.near * c.size(k - 1) + rng.normal(0, 4))
        t.lens = c.lens(k)
        r = t.step(c.picture(k), 1000 + c.dt * k)
        x, y = np.subtract((r.x, r.y), c.place(k))
        on = max(abs(x), abs(y)) < c.half * c.size(k)
        rows.append((bool(r.state == anchor.LOCKED), bool(on), round(float(x), 1), round(float(y), 1), round(t.size.total / 4096 / c.size(k), 2)))
        if tell:
            tell(k - c.sharp, c, t, rows[-1])
    return dict(seed=seed, to=round(c.to, 2), other=c.other, dt=c.dt, legs=c.legs, sharp=c.sharp, sigma=round(c.sigma, 1), rows=rows)

def marks(r):
    rows, dt = r['rows'][r['sharp']:], r['dt']
    longest = stay = 0
    for green, on, *_ in rows:
        stay = 0 if green else stay + dt * on
        longest = max(longest, stay)
    return longest, dt * sum(g and (r['other'] or not on) for g, on, *_ in rows), not rows[-1][0] and rows[-1][1]

def show(files):
    for f in files:
        rows = [json.loads(l) for l in open(f)]
        m = {r['seed']: marks(r) for r in rows if not r['other']}
        o = {r['seed']: marks(r) for r in rows if r['other']}
        far = [r['seed'] for r in rows if not r['other'] and abs(np.log(r['rows'][-1][4])) > .15]
        print(f, len(m), 'runs; white over 1 s though right:', sum(v[0] > 1000 for v in m.values()), '; at the end:', sum(v[2] for v in m.values()), '; beside it but green over 0.2 s:', [k for k, v in m.items() if v[1] > 200], '; size wrong at the end:', len(far),
              f'| something else, {len(o)} runs; green over 0.2 s:', [k for k, v in o.items() if v[1] > 200])
        print('  white:', [k for k, v in m.items() if v[0] > 1000])

def equal(seed):
    with ultra_arm.Beside('near', only=('step',)) as b:
        run(seed)
    return len(b.calls['step'])

def main():
    a = sys.argv[1:]
    if a[0] == 'show':
        return show(a[1:])
    if a[0] == 'equal':
        with multiprocessing.Pool(int(os.environ.get('JOBS', 4))) as pool:
            return print('equal:', sum(pool.imap_unordered(equal, range(int(a[1]), int(a[2])), 1)), 'frames')
    with multiprocessing.Pool(int(os.environ.get('JOBS', 4))) as pool, open(a[0], 'a') as out:
        for r in pool.imap_unordered(run, range(int(a[1]), int(a[2])), 1):
            print(json.dumps(r), file=out, flush=True)

if __name__ == '__main__':
    main()
