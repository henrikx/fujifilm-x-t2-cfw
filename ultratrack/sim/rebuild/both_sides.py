#!/usr/bin/env python3
"""A small search to both sides of the held distance, to find out the direction, then on that way. Which judge keeps the background out?

  both_sides.py FIRST LAST [LIMITS]     seeds FIRST to LAST - 1; LIMITS: also other limits than the chosen ones

Depths of field from the held distance, + nearer. The window's contrast is the model of ultratrack/sim/wrong_ask.py with 2 % noise a sample; the subject's own patch is a photograph through
sharpness.camera(), one frame of 1/125 s from the hand for each place of the lens.
"""
import collections, dataclasses, multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import sharpness as sh

@dataclasses.dataclass(frozen=True)
class Plan:
    name: str
    aside: float                        # the first look to each side
    step: float
    near: float                         # how far the lens goes at most
    far: float

PLANS = [Plan('2.5 aside, 10 / 10', 2.5, 2.5, 10, 10), Plan('2.5 aside, 10 / 7.5', 2.5, 2.5, 10, 7.5), Plan('2.5 aside, 10 / 5', 2.5, 2.5, 10, 5),
         Plan('1.25 aside, 10 / 5, steps of 1.25', 1.25, 1.25, 10, 5), Plan('1 aside, 10 / 3, steps of 1', 1, 1, 10, 3), Plan('1 aside, 10 / 10', 1, 2.5, 10, 10)]

def search(plan, judge, climb, limit, both=False, other=0.):
    """judge, climb: functions of the place, logarithms. both: climb has to say the same way, by `other`. -> the goal (0: stays), the places where the lens was."""
    a, places = plan.aside, [-plan.aside, 0., plan.aside]
    def way(f, least):
        lo, mid, hi = map(f, places[:3])
        d = 1 if hi > lo else -1
        return d if abs(hi - lo) > least and max(hi, lo) > mid else 0
    d = way(judge, limit)
    if not d or both and way(climb, other) != d:
        return 0., places
    xs = [-d * a, 0., d * a]
    while climb(xs[-1]) > climb(xs[-2]):
        x = xs[-1] + d * plan.step
        if abs(x) > (plan.near if d > 0 else plan.far) + 1e-9:
            return 0., places
        xs.append(x); places.append(x)
    (p, q, r), (u, v, w) = xs[-3:], map(climb, xs[-3:])
    den = (p - q) * (p - r) * (q - r)                               # the top of the parabola through three places
    k = (r * (v - u) + q * (u - w) + p * (w - v)) / den
    m = (r * r * (u - v) + q * q * (w - u) + p * p * (v - w)) / den
    return (float(np.clip(-m / 2 / k, min(xs), max(xs))) if k < 0 else q), places

JUDGES = 'window', 'own patch', 'both agree', 'window, then own patch after it'
CHOSEN = dict(zip(JUDGES, (.06, .15, .15, .06)))                    # log 2

def draw(rng, kind):
    """-> where the subject is, where the background, its share of the window, the half width of a peak; as in wrong_ask.py."""
    w = float(rng.choice((2, 3.5, 5, 8)))
    if kind == 'wrong':
        return 0., -float(rng.integers(3, 11)), float(rng.choice((.3, .4, .5, .6, .7, .8, .9))), w
    m, e = float(rng.integers(3, 9)), float(rng.choice((3, 6, 10, 15)))
    return (m if kind == 'nearer' else -m), (-e if kind == 'nearer' else -m - e), float(rng.choice((0, .3, .5, .7))), w

def seen(a):
    seed, limits = a
    rng, out = np.random.default_rng((seed, 75)), []
    texture, back = sh.detail(rng, 448), sh.detail(rng, 448)
    y, x = (np.mgrid[:448, :448] - 224.) / sh.FINER
    d = float(rng.choice((1, 2, 4, 8)))
    r = rng.uniform(.10, .22) * 974 / d
    mask = ((x / r) ** 2 + (y / r / rng.uniform(1, 1.5)) ** 2 < 1).astype(float)
    far, cut = sh.spectrum(back), sh.spectrum(mask)
    noise = float(rng.choice((1, 2, 4))) / 2
    n = int(np.clip(r / 2 * 1.4, 10, 24)) // 2
    for life in 'still', 'turns':
        v = rng.uniform(20, 150) * min(2 / d, 2) / 25 if life == 'turns' else 0.             # pixels of 640 in 40 ms
        for kind in 'wrong', 'nearer', 'away':
            at, behind, share, w = draw(rng, kind)
            p = sh.paths(rng, .008, 48)
            p = p - np.round(p.mean(1, keepdims=True) / 2) * 2
            order = {}
            def frame(place, k):
                near = sh.spectrum((np.roll(texture, int(k * v * sh.FINER), 1) if v else texture) * mask)
                q = p[k % 48]
                blur, bg = np.hypot(.4, sh.disc(at - place, 640)), np.hypot(.4, sh.disc(behind - place, 640))
                i = sh.camera(near, blur, path=q, step=2) + sh.camera(far, bg, path=q, step=2) * (1 - sh.camera(cut, blur, path=q, step=2))
                i = np.clip(np.rint(i + rng.normal(0, noise, i.shape)), 0, 255)
                return sh.fineness(i[28 - n:28 + n, 28 - n:28 + n], noise)
            patch, window = {}, {}
            def own(place):
                if place not in patch:
                    patch[place] = frame(place, 8 + len(patch))
                return patch[place]
            def fuji(place):
                if place not in window:
                    window[place] = float(np.log2((.1 + (1 - share) * .9 / (1 + ((place - at) / w) ** 2) + share * .9 / (1 + ((place - behind) / w) ** 2)) * (1 + rng.normal(0, .02))))
                return window[place]
            before = max(frame(0., k) for k in range(8))
            after = {}
            def kept(goal):
                key = round(goal, 1)
                if key not in after:
                    after[key] = max(frame(goal, 24 + k) for k in range(8))
                return after[key] - before > .05
            for plan in PLANS:
                for judge in JUDGES:
                    for limit in ((.03, .06, .12, .2) if 'window' in judge else (.05, .1, .15, .25)) if limits else (CHOSEN[judge],):
                        if judge == 'own patch':
                            goal, places = search(plan, own, own, limit)
                        elif judge == 'both agree':
                            goal, places = search(plan, own, fuji, limit, True, CHOSEN['window'])
                        else:
                            goal, places = search(plan, fuji, fuji, limit)
                            if judge != 'window' and goal and not kept(goal):
                                goal = 0.
                        out.append((plan.name, judge, limit, life, kind, at, goal, max(map(abs, places)), len(places)))
            for reach in 10, 7.5, 5:                # as today, but farther: no look to the other side
                g = sh.scan(-at, -behind, share, w, reach, rng.normal(0, .02, int(reach / 2.5) + 1)) if kind != 'nearer' else None
                out.append((f'one way farther, {reach}', 'window', 0, life, kind, at, -(g or 0.), reach, int(reach / 2.5) + 1))
                out.append((f'one way farther, {reach}', JUDGES[3], 0, life, kind, at, -g if g and kept(-g) else 0., reach, int(reach / 2.5) + 1))
    return out

def main():
    first, last, limits = int(sys.argv[1]), int(sys.argv[2]), len(sys.argv) > 3
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        rows = [r for l in pool.imap_unordered(seen, [(n, limits) for n in range(first, last)], 2) for r in l]
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r[3], *r[:3]].append(r)
    print('| subject | search | judge | limit | not moved: taken away by over 3 depths | nearer: found | away: found | moved, made worse | places, median: not moved / found |\n|' + '---|' * 9)
    for (life, plan, judge, limit), g in groups.items():
        wrong, near, away = ([r for r in g if r[4] == k] for k in ('wrong', 'nearer', 'away'))
        found = lambda r: abs(r[6] - r[5]) <= 2.5 and r[6]
        share = lambda l, f: f'{sum(bool(f(r)) for r in l)} of {len(l)}'
        worse = lambda r: abs(r[6] - r[5]) > abs(r[5]) + .5
        count = [np.median([r[8] for r in l] or [0]) for l in (wrong, [r for r in near + away if found(r)])]
        print(f'| {life} | {plan} | {judge} | {limit} |', share(wrong, lambda r: abs(r[6]) > 3), '|', share(near, found), '|', share(away, found), '|', share(near + away, worse), f'| {count[0]:.0f} / {count[1]:.0f} |')

if __name__ == '__main__':
    main()
