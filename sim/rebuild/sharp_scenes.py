#!/usr/bin/env python3
"""Searches farther at the side in the scenes of size_scenes.py, with the lens moving: is the subject itself sharper afterwards? UltraTrack follows all the way.

  sharp_scenes.py FOLDER FIRST LAST [CASE ...]
  sharp_scenes.py fresh FOLDER FIRST LAST         the same with people who walk, stop, turn, move their arms, in changing light; for the rules of sharp_rules.py too

The subject is asked for 1.5 s after it began to go away (far:K), or though it only turns, moves its arms and so on. What Fuji's scan answers is that of sharpness.scan(), with the
background 3 to 12 depths of field behind; for one scene up to VARIANTS different answers. 0.3 s for the search, then 8 calm frames.
"""
import copy, multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
import anchor, sharpness as sh, size_scenes as sc
from distance import blurred

VARIANTS, FRAMES, LIMIT = 6, 8, .05
CASES = 'turn', 'arms', 'busy', 'cover', 'far:2', 'far:4'
plain = sc.disc

class Scene(sc.Scene):
    def __init__(s, case, seed):
        sc.disc = lambda focus, d: 0.
        super().__init__(case, seed)
        s.sharp, s.wall = s.back, s.far
        s.focus, s.wide = s.d0, None

    def picture(s, t):
        """The lens at s.focus, the background at s.wall."""
        sc.disc = lambda _, d: plain(s.focus, d)
        wide = max(plain(s.focus, s.wall) / 4 * s.per / 17, .3)
        if wide != s.wide:
            s.back, s.wide = blurred(s.sharp, wide), wide
        return anchor.Pyramid(s.frame(t))

def at(d0, n):
    """The distance n depths farther than d0."""
    return 1 / max(1 / d0 - n / sh.depths(1e9, 1.), 1e-3)

def crop(pyramid, tracker):
    return anchor.cut(pyramid.level[320], 320, 28, tracker.px, tracker.py, pyramid.rows[320], pyramid.cols[320])[..., 0]

def frozen(p, k, d, was):
    return patch(p, k, d), 0. if was is None else max(abs(k.px - was[0]), abs(k.py - was[1])) / 16

def run(a):
    folder, case, seed = a
    name = os.path.join(folder, f'judge-{case.replace(":", "")}-{seed}.npz')
    if os.path.exists(name):
        return np.load(name)['rows'].tolist()
    s, rng = Scene(case, seed), np.random.default_rng((seed, 73))
    ask = s.go + 1500 if s.k else s.rest + rng.uniform(1500, 4000)
    tracker, before, out, last = None, [], [], None
    behind = rng.uniform(3, 12)
    moved = -sh.depths(s.d0, s.distance(ask))
    s.wall = at(s.d0, moved + behind)
    s.focus = s.d0
    for t in np.arange(s.rest - 200, ask, sc.DT):
        p = s.picture(t)
        if tracker is None:
            tracker = anchor.Tracker(tuple(int(round(v)) for v in s.where(t)))
        tracker.step(p, int(round(t)))
        before.append((sh.fineness(crop(p, tracker)), *frozen(p, tracker, s.focus, last)))
        last = tracker.px, tracker.py
    for _ in range(200):
        goal = sh.scan(moved, moved + behind, rng.uniform(.3, .9), rng.uniform(2, 8), noise=rng.normal(0, .02, 5))
        if goal is None or any(abs(goal - o[3]) < .5 for o in out):
            continue
        k, after, was = copy.deepcopy(tracker), [], last
        for i, u in enumerate(np.arange(t + sc.DT, t + 300 + sc.DT * (FRAMES + 1), sc.DT)):
            s.focus = at(s.d0, goal if u > t + 300 else 5 * (u - t) / 150)
            p = s.picture(u)
            k.step(p, int(round(u)))
            if u > t + 300:
                after.append((sh.fineness(crop(p, k)), *frozen(p, k, s.focus, was)))
            was = k.px, k.py
        out.append((s.d0, moved, behind, goal, max(after[:FRAMES])[0] - max(before[-FRAMES:])[0], -sh.depths(s.d0, s.distance(u)),
                    sh.verdict(*([f for _, f, v in l if v <= sh.CALM] for l in (before[-FRAMES:], after[:FRAMES])), LIMIT), min(sum(v <= sh.CALM for *_, v in l) for l in (before[-FRAMES:], after[:FRAMES]))))
        s.focus = s.d0
        if len(out) == VARIANTS:
            break
    np.savez(name, rows=np.array(out).reshape(-1, 8))
    return out

# The judge as it was frozen before the fresh scenes were drawn: 8 frames before the search and 8 after it, of these the calm ones (the subject moved by at most sh.CALM pixels of 640
# in 33 ms), noise taken off, a patch for a subject 32 cm wide at the lens's distance, sharper by LIMIT. No calm frame before or after: back.
NOISE = 1.                              # levels at 320 wide: 2 at 640

def patch(pyramid, tracker, d):
    n = int(np.clip(.16 * 974 / d * .7, 10, 24)) // 2
    return sh.fineness(crop(pyramid, tracker)[14 - n:14 + n, 14 - n:14 + n], NOISE)

class Life(Scene):
    """busy of size_scenes.py; every second one walks, stands still and walks on instead of to and fro all the time. Every third comes nearer or goes away as well."""
    def __init__(s, seed):
        super().__init__('busy', seed)
        rng = s.dice = np.random.default_rng((seed, 76))
        s.stops, s.moves = bool(seed // 4 % 2), seed % 3 == 0
        if s.stops:
            room, x, t, path = 45 / sc.FOCAL * s.d0, 0., s.rest, [(0., 0.)]
            path = [(t, x)]
            while t < s.end + 2000:
                to = rng.uniform(-room, room)
                t += abs(to - x) / rng.uniform(.3, 1.2) * 1000 + 200; path.append((t, to))
                t += rng.uniform(500, 1500); path.append((t, to)); x = to
            at_, xs = zip(*path)
            s.lateral = lambda t: float(np.interp(t, at_, xs))
        if s.moves:
            s.k = float(rng.choice((2, 4)) * rng.choice((-1, 1)))
            s.ratio = max(1 + s.k * s.d0 / sc.HYPER, .4)
            s.takes = max(float(rng.choice((500, 1000, 2000, 3000))), abs(s.d0 / s.ratio - s.d0) / 3 * 1000)                 # Scene.distance goes by these
        s.behind = float(rng.uniform(5.5, 10))
        s.wall = at(s.d0, max(-sh.depths(s.d0, s.d0 / s.ratio), 0) + s.behind)

def life(a):
    folder, seed = a
    name = os.path.join(folder, f'life-{seed}.npz')
    if os.path.exists(name):
        return seed, np.load(name)['answers']
    s = Life(seed)
    rng, tracker, rows, fine, coarse, answers = s.dice, None, [], [], [], []
    asks = [s.go + 1500, s.go + 3500] if s.moves else [s.rest + rng.uniform(1500, 4000), s.rest + rng.uniform(4500, 7000)]
    past = []                                                   # frame by frame: fineness, how far the subject moved
    def look(pyramid, k, t):
        old = k.px, k.py
        r = k.step(pyramid, int(round(t)))
        return r, (patch(pyramid, k, s.focus), max(abs(k.px - old[0]), abs(k.py - old[1])) / 16)
    for t in np.arange(0, s.end, sc.DT):
        p = s.picture(t)
        x, y = s.where(t)
        if tracker is None:
            w = s.parts[-1].axes[0] * sc.FOCAL / s.d0 * .4
            tracker = anchor.Tracker((int(round(x + rng.uniform(-w, w))), int(round(y + rng.uniform(-w, w)))))
        r, one = look(p, tracker, t)
        past.append(one)
        if t >= s.rest - 1500:
            for out, w, n in ((fine, 320, sc.FINE), (coarse, 160, sc.COARSE)):
                out.append(anchor.cut(p.level[w], w, n, tracker.px, tracker.py, p.rows[w], p.cols[w]).astype(np.uint8))
            rows.append((t, tracker.px, tracker.py, r.state, *tracker.shift, tracker.vx, tracker.vy, r.first, r.recent, tracker.light, x, y, s.distance(t), tracker.blob.r, tracker.tones.r))
        if not asks or t < asks[0]:
            continue
        asks.pop(0)
        moved = -sh.depths(s.d0, s.distance(t))                         # farther
        way = -1 if s.moves and s.k > 0 else 1                          # which way is asked: the right one, or farther for nothing
        far = -sh.depths(s.d0, s.wall)
        n = 0
        for _ in range(200):
            goal = sh.scan(way * moved, way * far, rng.uniform(.3, .9), rng.uniform(2, 8), noise=rng.normal(0, .02, 5))
            if goal is None or not s.moves and goal < 5:                # a background is offered
                continue
            k, after = copy.deepcopy(tracker), []
            for u in np.arange(t + sc.DT, t + 300 + sc.DT * (FRAMES + 1), sc.DT):
                s.focus = at(s.d0, way * (goal if u > t + 300 else 5 * (u - t) / 150))
                _, one = look(s.picture(u), k, u)
                if u > t + 300:
                    after.append(one)
            s.focus = s.d0
            b, c = past[-FRAMES:], after[:FRAMES]
            calm = lambda l: [f for f, v in l if v <= sh.CALM]
            wx, wy = s.where(u)
            on = np.hypot(k.px / 16 - wx, k.py / 16 - wy) < max(.25 * sc.FOCAL / s.d0, 16)
            answers.append((len(asks), n, s.d0, moved, way * goal, sh.verdict(calm(b), calm(c), LIMIT), len(calm(b)), len(calm(c)), max(f for f, _ in c) - max(f for f, _ in b) > LIMIT, r.state, on, s.stops))
            n += 1
            if n == 3:
                break
    np.savez(name, rows=np.array(rows), fine=np.array(fine), coarse=np.array(coarse), d0=s.d0, rest=s.rest, go=s.go, takes=s.takes, ratio=s.ratio, answers=np.array(answers, float).reshape(-1, 12))
    return seed, np.array(answers, float).reshape(-1, 12)

def interval(k, n):
    """95 %, Clopper and Pearson, by halving."""
    from math import comb
    below = lambda p, k: sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    def solve(f):
        lo, hi = 0., 1.
        for _ in range(50):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if f(m) else (lo, m)
        return lo
    return 0. if k == 0 else solve(lambda p: 1 - below(p, k - 1) < .025), 1. if k == n else solve(lambda p: below(p, k) > .025)

def fresh(folder, first, last):
    os.makedirs(folder, exist_ok=True)
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        got = list(pool.imap(life, [(folder, n) for n in range(first, last)], 1))
    a = np.array([(n, *r) for n, l in got for r in l])
    off = np.abs(a[:, 5] - a[:, 4])
    def say(what, g, col=6):
        if not len(g): return print('|', what, '| 0 |')
        k, n = int(g[:, col].sum()), len(g)
        scenes = {q: g[g[:, 0] == q][:, col].any() for q in set(g[:, 0])}
        few = (g[:, 7] == 0) | (g[:, 8] == 0)
        lo, hi = interval(sum(scenes.values()), len(scenes))
        print(f'| {what} | {k} of {n} | {sum(scenes.values())} of {len(scenes)} ({lo:.0%} to {hi:.0%}) | {int(few.sum())} of {n} |')
    print('| | sharper: the new distance is kept | scenes with at least one kept (95 %) | no calm frame before or after, so back |\n|---|---|---|---|')
    still = a[:, 4].round(0) == 0
    for what, m in (('background, off by over 5', off > 5), ('... walks to and fro', (off > 5) & (a[:, 12] == 0)), ('... walks and stops', (off > 5) & (a[:, 12] == 1)), ('... first answer of each question', (off > 5) & (a[:, 2] == 0)),
                    ('... the square on the subject and sure', (off > 5) & (a[:, 11] == 1) & (a[:, 10] == 0)), ('off by 3 to 5', (off > 3) & (off <= 5)), ('found, within 3', (off <= 3) & ~still), ('... away', (off <= 3) & (a[:, 4] > .5)), ('... nearer', (off <= 3) & (a[:, 4] < -.5))):
        say(what, a[m])
    say('without the rule of calm frames: background', a[off > 5], 9)
    say('without it: found', a[(off <= 3) & ~still], 9)

def main():
    if sys.argv[1] == 'fresh':
        return fresh(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    folder, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(folder, exist_ok=True)
    todo = [(folder, c, n) for n in range(first, last) for c in sys.argv[4:] or CASES]
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        rows = list(zip(todo, pool.imap(run, todo, 1)))
    print('| ask | answers | after it off by over 5 depths, not noticed | off by 3 to 5, not noticed | found (within 3), kept |\n|---|---|---|---|---|')
    for what, k in (('wrong', lambda c: 'far' not in c), ('right', lambda c: 'far' in c), *((c, lambda q, c=c: q == c) for c in CASES)):
        g = [o for (_, c, _), l in rows for o in l if k(c)]
        off = lambda o: abs(o[3] - o[1])
        kept = lambda l: f'{sum(o[4] > LIMIT for o in l)} of {len(l)}'
        print('| frozen', what, '|', f'background {sum(o[6] for o in g if off(o) > 5):.0f} of {sum(off(o) > 5 for o in g)}, 3 to 5 {sum(o[6] for o in g if 3 < off(o) <= 5):.0f} of {sum(3 < off(o) <= 5 for o in g)}, found {sum(o[6] for o in g if off(o) <= 3):.0f} of {sum(off(o) <= 3 for o in g)}, no calm frames {sum(o[7] == 0 for o in g)} of {len(g)} |')
        print('|', what, '|', len(g), '|', kept([o for o in g if off(o) > 5]), '|', kept([o for o in g if 3 < off(o) <= 5]), '|', kept([o for o in g if off(o) <= 3]), '|')
    for (_, c, n), l in rows:
        for o in l:
            if (abs(o[3] - o[1]) > 5) == (o[4] > LIMIT):
                print(c, n, ' '.join(f'{v:.2f}' for v in o))

if __name__ == '__main__':
    main()
