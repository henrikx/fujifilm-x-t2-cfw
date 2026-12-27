#!/usr/bin/env python3
"""When to ask for a short search at the side: the rule of size_signal.py beside others that know how many depths of field a change of size is, or look at how sharp the subject
is. On the runs of size_scenes.py.

  sharp_rules.py FOLDER [FOLDER ...] [first=N] [last=N] [rules=frozen|camera]       a table of the rules; camera: as ultratrack/follow/ultra_size.c has them
"""
import collections, dataclasses, glob, multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
import sharpness as sh, size_signal as ss
from size_scenes import STILL

def read(img, w, h, wide, high):
    """read() of size_signal.py with a size across and another one down."""
    c = (img.shape[0] - 1) * 128
    (i, f), (j, g) = ((at >> 8, at & 255) for n, size in ((w, wide), (h, high)) for at in [c + ((2 * np.arange(n) - n + 1) * size >> 1)])
    a = img[j][:, i] * (256 - f) + img[j][:, i + 1] * f
    b = img[j + 1][:, i] * (256 - f) + img[j + 1][:, i + 1] * f
    return (a * (256 - g[:, None]) + b * g[:, None]) >> 16

BLOCK = 8                               # frames of which the sharpest counts

@dataclasses.dataclass
class Rule:
    name: str = ''
    depths: float = 0                   # so many the change of size has to be, at the distance of the lens; 0: 10 % everywhere
    least_size: int = 0                 # but never less, 3/512
    most_size: int = 99                 # and never asked for more
    gain: int = 22                      # Rule.least of size_signal.py
    times: int = 3
    softer: float = 0                   # and so much less fine than at the look (log 2) ...
    visible: float = 0                  # ... but only if the change is so many depths, where it can be seen; less: size alone
    alone: float = 0                    # and without a change of size of that much: so much less fine, BLOCK frames three times
    down: int = -999                    # so much better than no change it has to fit with only the height changed: a person who turns becomes wider or narrower, not taller
    away: bool = True

class Signal(ss.Signal):
    """Also tells smaller (-1), as before Fuji's window was looked at."""
    def __init__(s, rule, d0, number=2.):
        super().__init__(ss.Rule(limit=0, least=0, times=1, alike=0, pause=0, wait=0, depths=0, taller=None))
        s.rule, s.kept, s.first, s.count, s.since, s.last, s.quiet, s.way, s.soft = rule, collections.deque(maxlen=BLOCK), None, 0, 0, -9999, 0, 0, 0
        per = sh.depths(d0, d0 / (1 + 3 / 512), number)                 # depths for a step of 3/512
        s.per = per
        s.limit = min(max(17 if not rule.depths else rule.depths / per, rule.least_size), rule.most_size)

    def step(s, img, fine, time, dt, state, shift, held, searched=0):
        measured, had = s.measures, s.detail
        super().step(img, time, dt, state, shift, held, searched)
        r = s.rule
        if not held:
            s.first = None; s.kept.clear(); s.count = 0
            return 0
        if not s.detail or s.detail != had:                             # a new look: how sharp it is belongs to it
            s.first = None; s.count = s.soft = 0; s.since = time
            if not had: s.kept.clear()
        if s.fine_wanted and max(map(abs, shift)) <= 2 * dt:
            s.kept.append(sh.fineness(fine))
            if s.first is None and len(s.kept) == BLOCK and s.detail:
                s.first = max(s.kept)
        if s.measures == measured:
            return 0
        fell = s.first - max(s.kept) if s.first is not None else 0
        low = min(s.cost[1:])
        best = s.cost.index(low, 1)
        ok = low <= s.r.unlike and 1 < best < ss.ALL - 1
        change = s.change if ok else 0
        tall = 0
        if r.down > -999 and s.detail:                       # one more reading: as high as at the last measurement, but no wider
            w = read(img, ss.WIDE, ss.HIGH, 256, 256 + s.before * 3 // 2)
            m = w[ss.REACH:-ss.REACH]; mean = int(m.sum()) // m.size
            tall = s.cost[0] - s.unlike(w, mean, int(np.abs(m - mean).sum()))
        s.before = change
        way = (change >= s.limit) - (change <= -s.limit * (1 - min(s.limit * 3 / 512, .3)))
        if ok and s.cost[0] - low < r.gain: way = 0
        if tall < r.down or way < 0 and not r.away: way = 0
        if way and r.softer and abs(change) * s.per >= r.visible and fell < r.softer: way = 0
        if r.alone and ok and not way:
            s.soft = s.soft + 1 if fell > r.alone else 0
            if s.soft >= 3:
                way = 1 if change >= 0 else -1
        if way != s.way or not way:
            s.count, s.since, s.way = 0, time, way
        if not way:
            return 0
        s.count += 1
        if s.count < r.times or time - s.since < 390 or time - s.last < 3000:
            return 0
        s.last, s.count = time, 0
        return way
    before = 0
    fine_wanted = True

class Camera(ss.Signal):
    """The camera's own, size_signal.py, for the same table."""
    def __init__(s, d0, **rule):
        super().__init__(ss.Rule(**rule))
        s.way, s.asked_at = ss.way_of(d0, unit=s.r.unit), -s.r.pause

    def step(s, img, fine, *rest):
        return super().step(img, *rest, 1, s.way, s.r.depth, unit=s.r.unit)

@dataclasses.dataclass
class Own:
    name: str
    rule: dict
    softer = alone = away = 0
CAMERA = [Own('before', dict(depths=0, taller=None)), Own('taller', dict(depths=0)), Own('depths', dict(taller=None)), Own('taller, depths', {}),
          Own('taller, depths, 12 everywhere', dict(least=12)), Own('taller, depths, 22 everywhere', dict(least_near=22)), Own('taller, depths, as at f/1.4', dict(depth=28)), Own('taller, depths, floor 10', dict(floor=10)),
          Own('taller 6, depths', dict(taller=6)), Own('taller 4, depths', dict(taller=4)), Own('taller 4', dict(taller=4, depths=0))]

# the same camera code with other lenses, f/2: 40 units in a depth of field; 5, as a 35 mm f/2 has, and 5.9, of which the camera keeps 5; and as before, when every lens was taken for the first
LENSES = [Own('40 units', {}), Own('5 units', dict(depth=5, unit=344)), Own('5.9 units', dict(depth=5, unit=293)), Own('5 units, before', dict(depth=5, unit=344, near=0)), Own('5.9 units, before', dict(depth=5, unit=293, near=0))]

def run(a):
    name, rules = a
    z = np.load(name)
    rows, coarse, fine, d0, rest = z['rows'], z['coarse'][..., 0].astype(np.int32), z['fine'][..., 0], float(z['d0']), float(z['rest'])
    out = []
    for rule in rules:
        s = Signal(rule, d0) if isinstance(rule, Rule) else Camera(d0, **rule.rule); s.fine_wanted = bool(rule.softer or rule.alone)
        tries, side, searched, last = [], 0, 0, rest - 33
        for r, c, f in zip(rows, coarse, fine):
            if r[0] < rest: continue
            held = abs(r[1] / 16 - 320) > 135; side += held
            if len(tries) > searched and r[0] - tries[-1][0] >= 500: searched += 1
            sign = s.step(c, f[42:70, 42:70], int(r[0]), int(r[0]) - int(last), int(r[3]), (int(r[4]), int(r[5])), int(held), searched)
            last = r[0]
            if sign > 0 or sign and rule.away: tries.append((float(r[0]), sign, sh.depths(d0, r[13])))
        out.append(dict(name=os.path.basename(name)[:-4], minutes=side / 1800, tries=tries, d0=d0, go=float(z['go']), takes=float(z['takes']), ratio=float(z['ratio']), depths=sh.depths(d0, d0 / float(z['ratio']))))
    return out

GROUPS = ('nearer 3-6', 'nearer 6-12', 'nearer 12-', 'away 3-6', 'away 6-12', 'away 12-')
def group(d):
    n = abs(d)
    return None if n < 3 else ('nearer ' if d > 0 else 'away ') + ('3-6' if n < 6 else '6-12' if n < 12 else '12-')

def table(rules, results, note=''):
    print(f'\n{note}\n| rule | needless, nearer + away | a minute | ' + ' | '.join(GROUPS) + ' | asked with under 3 depths changed | wrong way | median s |\n|' + '---|' * (len(GROUPS) + 6))
    for i, rule in enumerate(rules):
        rows = [r[i] for r in results]
        still = [r for r in rows if r['ratio'] == 1]
        minutes = sum(r['minutes'] for r in still); t = [x[1] for r in still for x in r['tries']]
        cells = []
        right = lambda r: any(x[1] * r['depths'] > 0 and x[0] >= r['go'] for x in r['tries'])
        for g in GROUPS:
            l = [r for r in rows if r['ratio'] != 1 and group(r['depths']) == g]
            cells.append(f'{sum(map(right, l))} of {len(l)}')
        moved = [r for r in rows if r['ratio'] != 1]
        small = sum(bool(r['tries']) and abs(r['depths']) < 3 for r in moved); n = sum(abs(r['depths']) < 3 for r in moved)
        wrong = sum(x[1] * r['depths'] < 0 for r in moved for x in r['tries'])
        late = [r['tries'][0][0] - r['go'] for r in moved if r['tries'] and abs(r['depths']) >= 3]
        print(f'| {rule.name} | {t.count(1)} + {t.count(-1)} in {minutes:.0f} | {len(t) / max(minutes, .01):.2f} |', ' | '.join(cells), f'| {small} of {n} | {wrong} | {np.median(late or [np.nan]) / 1000:.1f} |')

# chosen on the seeds 3000-3039: '4 depths, gain 12, height 8'
FROZEN = [Rule('today, both ways'), Rule('4 depths, gain 12, height 8, both ways', depths=4, gain=12, down=8),
          Rule('today, nearer only', away=False), Rule('today with height 8, nearer only', down=8, away=False), Rule('4 depths, gain 12, height 8, nearer only', depths=4, gain=12, down=8, away=False)]
RULES = [Rule('today, both ways'), Rule('4 depths', depths=4), Rule('today, height 4', down=4), Rule('today, height 8', down=8),
         *(Rule(f'{n} depths, gain {g}, height {h}', depths=n, gain=g, down=h) for n in (3, 4) for g in (12, 16) for h in (4, 6, 8, 12)),
         Rule('4 depths, gain 12, height 6, four times', depths=4, gain=12, down=6, times=4),
         Rule('4 depths, gain 12, height 6, softer by 0.05 from 5', depths=4, gain=12, down=6, softer=.05, visible=5),
         *(Rule(f'today, and softer by {f}', softer=f) for f in (.05, .15)), *(Rule(f'softer alone by {f}', alone=f) for f in (.2, .4))]

def main():
    where = dict(a.split('=') for a in sys.argv[1:] if '=' in a)
    first, last = int(where.get('first', 0)), int(where.get('last', 1 << 30))
    rules = dict(frozen=FROZEN, camera=CAMERA, lenses=LENSES).get(where.get('rules'), RULES)
    names = sorted(n for f in sys.argv[1:] if '=' not in f for n in glob.glob(f.rstrip('/') + '/*.npz') if first <= int(n[:-4].rsplit('-', 1)[1]) < last)
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool:
        results = pool.map(run, [(n, rules) for n in names], 2)
    table(rules, results, f'all, {len(names)} runs')
    for lo, hi in ((0, 1.4), (1.4, 2.8), (2.8, 5.6), (5.6, 12)):
        table(rules, [r for r in results if lo <= r[0]['d0'] < hi], f'{lo} to {hi} m')

if __name__ == '__main__':
    main()
