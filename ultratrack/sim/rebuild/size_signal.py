#!/usr/bin/env python3
"""Does the subject's size in the picture tell that its distance has changed? A prototype beside the tracker; it changes nothing in it.

  size_signal.py FOLDER [table ...] [NAME=VALUE ...]       on the runs of size_scenes.py. table: rule cases distance size missed, or one of the sweeps below

At the side of the picture, in the first calm moment, a look of 24 x 20 samples (96 x 80 pixels of 640) is taken of what the square is on. Five times
a second the picture is read there as if everything had become 1 + 3 k / 32 times as large, one size a frame, and compared with the look at the best
shift. The size with the least difference counts if it is clearly better than no change at all, if it is a change of more than some depths of field (near; else 10 % at
the least), and if a last reading, as high as the measurement before found it but as wide as at first, is better than no change too: who turns round gets wider, not taller.
Integers: ultratrack/follow/ultra_size.c does the same, to the last bit.
"""
import collections, dataclasses, functools, glob, multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
import anchor
from grown import H, HIGH, REACH, W, WIDE, read
SAME = 8                        # index of size 1
SIZES = [64 + 24 * k for k in range(17)]                # / 256
ALL = 6                         # sizes in a measurement: no change, and five around the last one

@dataclasses.dataclass
class Rule:
    limit: int = 17             # the least change of size, 3/512: 10 %
    depths: int = 4             # and the least one in depths of field, if the distance is known; 0: 10 % everywhere
    near: int = 1500            # mm: nearer than that the depths alone count ...
    floor: int = 8              # ... but never less than this, 3/512: 5 %
    least_near: int = 12        # and `least` is this
    taller: int = 8             # so much better than no change the height alone has to be; None: not asked
    unlike: int = 110           # of 240: accepted difference at the best size
    least: int = 22             # and so much worse no change has to be
    contrast: int = 8           # levels, the least a look needs
    times: int = 3              # in a row
    alike: int = 500            # and for so many ms, if there are more than 30 pictures a second
    calm: int = 2               # 1/16 pixel a ms: 4 pixels a frame at 30 a second
    pause: int = 3072           # ms from one try to the next, at the least
    wait: int = 1500            # ms after a try until a new look, if nobody says that the search has ended
    renew: int = 5              # times that nothing fits: a new look
    both: bool = False          # smaller is asked for too: ultratrack/follow/ with BOTH_SIDES
    settle: int = 0             # 3/512 from one measurement to the next: with so much it is still coming or going, and nothing is asked yet ... Tried only, not in ultratrack/follow/ (ultratrack/docs/study/focus-pulse.md): 3
    longest: int = 8            # ... until so many times in a row
    search: int = 500           # for tests: ms that a search takes
    depth: int = 40             # for tests: the depth of field, in the lens's units: f/2; 0: nothing is known
    unit: int = 43              # for tests: how far a unit of the lens goes in the picture, 1/100 um (UNIT); another one for each lens
    noise: float = 0.           # for tests: added to the picture, levels at this width

UNIT = 43                       # of the emulator's lens; a 35 mm f/2 has 5 units in a depth of field at f/2 where this has 40, so about 344

def way_of(metres, focal=35, unit=UNIT):
    """The lens's way from infinity to there, in its units."""
    return round(focal ** 2 / metres / (unit / 100))

class Signal:
    """step() -> 1 the subject has come nearer, else 0. Gone away is not told: farther is not searched. With Rule.both it is, as -1; the camera code
    then only says that there is a change."""
    def __init__(s, rule=None):
        s.r = rule or Rule()
        s.key = s.next = s.asked_at = s.mean = s.k = s.index = s.patience = s.alike = 0
        s.detail = 0                                    # 0: no look
        s.zoom = 0                                      # its step then
        s.cost = [0] * ALL
        s.height = s.before = 0                         # the change, 3/512, that the last reading has in its height alone; and the one in the last measurement, 0 if nothing fitted
        s.sizes = s.measures = s.unfit = s.change = 0

    def unlike(s, w, mean, detail):
        look = np.clip(mean + ((s.look - s.mean) * (detail * 256 // s.detail) >> 8), 0, 255)            # with the light and the contrast of now: a blur takes some away
        level = detail // 32 + H * WIDE // 16                                                           # contrast, and two levels
        d = np.abs(np.lib.stride_tricks.sliding_window_view(w, (H, W)) - look[:, REACH:-REACH])
        d = d.reshape(*d.shape[:2], H // 4, 4, W // 8, 8).sum((3, 5))
        return int(np.minimum(d, 2 * level).sum((2, 3)).min()) * 8 // level

    def step(s, img, time, dt, state, shift, held, searched=0, pressed=1, way=0, depth=0, focal=350, unit=UNIT, zoom=0):
        """img: brightness around the square, square, 160 wide picture. dt: ms since the last frame. held: `pressed` while the focus is held on a subject at the side; that is
        another number at each press. searched: how many short searches are over.
        way: of the lens from infinity, depth: of field, both in the lens's units, 0: not known; focal: length, 1/10 mm; unit: 1/100 um in the picture, what the lens says of itself, 16 bits. zoom: its step."""
        r, key = s.r, pressed + 2 * searched
        if held != pressed or s.key != key or s.zoom != zoom:       # another focal length: larger or smaller, and nothing has moved
            s.key, s.zoom, s.detail = key, zoom, 0
            return s.usual(time)
        if max(map(abs, shift)) > r.calm * dt:
            s.index = 0
        elif time >= s.next and (s.detail or state == anchor.LOCKED):
            return s.measure(img, time, way, depth, focal, unit)
        return 0

    def usual(s, time):
        s.next, s.alike, s.index = time, 0, 0
        return 0

    def least(s, way, depth, focal, unit):
        """The least change that counts, 3/512, and how much better than none it has to be."""
        r, limit, near = s.r, 0, False
        if way > 0 and r.depths:                        # change * way = how far it is out of focus
            limit = r.depths * 512 * depth // 3 // way
            known = focal and 0 < unit < 1 << 15        # else never near
            near = limit > 0 and known and way * unit // 2 * (r.near // 500) > focal * focal        # way: focal length ^ 2 / distance
        return max(limit, r.floor if near else r.limit), r.least_near if near else r.least

    def measure(s, img, time, way, depth, focal, unit):
        r = s.r
        size = SIZES[s.k + s.index - 3 if 0 < s.index < ALL else SAME]
        w = read(img, WIDE, HIGH, size, 256 + s.height * 3 // 2 if s.index == ALL else size)
        rows = w[REACH:-REACH]
        mean = int(rows.sum()) // rows.size
        detail = int(np.abs(rows - mean).sum())
        s.sizes += 1
        if not s.detail:
            if detail < r.contrast * rows.size:
                return 0
            s.look, s.mean, s.detail, s.k, s.patience = rows, mean, detail, SAME, r.renew - 1
            return s.usual(time)
        cost = s.unlike(w, mean, detail)
        s.index += 1
        if s.index > ALL:
            if s.cost[0] - cost < r.taller:
                return s.usual(time)
        else:
            s.cost[s.index - 1] = cost
            if s.index < ALL:
                return 0
            if not s.fits(way, depth, focal, unit):
                return s.usual(time)
            if r.taller is not None:
                return 0                                # the height in the next frame
        s.index = 0
        s.alike = (s.alike + 1) & 255
        if s.alike < r.times or time - s.next < r.alike or time - s.asked_at < r.pause:
            return 0
        if r.settle and abs(s.before - s.height) >= r.settle and s.alike < r.longest:
            return 0
        s.alike, s.asked_at, s.next = 0, time, time + r.wait           # the look stays until the search is over, and if there is none it is asked again
        return 1 if s.change > 0 else -1

    def fits(s, way, depth, focal, unit):
        """After all sizes: is the best one a change that counts?"""
        r = s.r
        s.measures += 1
        s.height, s.before = s.before, 0
        best = min(range(1, ALL), key=s.cost.__getitem__)
        k, low = s.k + best - 3, s.cost[best]
        if 5 <= k <= len(SIZES) - 3:                    # else the sizes around it would be too small or too large to read
            s.k = k
        if low > r.unlike:
            s.unfit += 1
            if not s.patience:
                s.detail = 0
            s.patience = (s.patience - 1) & 255
            return False
        s.patience = r.renew - 1
        if best in (1, ALL - 1):                        # it may go on beside them
            return False
        s.change = s.before = 16 * (k - SAME) + anchor.vertex(s.cost, best)
        limit, least = s.least(way, depth, focal, unit)
        return (abs(s.change) if r.both else s.change) >= limit and s.cost[0] - low >= least

@functools.lru_cache(1)
def load(name):
    z = np.load(name)
    return {k: z[k] if z[k].ndim else z[k].item() for k in z if k not in ('fine', 'coarse')}, z['coarse'][..., 0].astype(np.int32)

def run(a):
    name, rule = a
    z, crops = load(name)
    signal, out, side, searched, largest, last = Signal(rule), [], 0, 0, 0, int(z['rest']) - 33
    signal.asked_at = -rule.pause
    rng, way = np.random.default_rng(len(crops)), way_of(z['d0'], unit=rule.unit)
    for r, img in zip(z['rows'], crops):
        if rule.noise:
            img = np.clip(np.rint(img + rng.normal(0, rule.noise, img.shape)), 0, 255).astype(np.int32)
        if r[0] < z['rest']:
            continue
        held = abs(r[1] / 16 - 320) > 135
        side += held
        if len(out) > searched and r[0] - out[-1][0] >= rule.search:
            searched += 1
        sign = signal.step(img, int(r[0]), int(r[0]) - last, int(r[3]), (int(r[4]), int(r[5])), int(held), searched, 1, way, rule.depth, unit=rule.unit)
        last = int(r[0])
        largest = max(largest, signal.change, key=abs)
        if sign:
            out.append((float(r[0]), sign, z['rows'][0][13] / r[13]))
    minutes = side * float(np.median(np.diff(z['rows'][:, 0]))) / 60000
    return dict(case=os.path.basename(name)[:-4].split('-')[-2], name=os.path.basename(name)[:-4], minutes=minutes, tries=out, sizes=signal.sizes / max(side, 1),
                speaks=(signal.measures - signal.unfit) * .2 / max(minutes * 60, 1), why=f'{signal.measures} measures, unlike {signal.unfit}, largest {1 + largest * 3 / 512:.2f}', **{k: z[k] for k in ('d0', 'ratio', 'go', 'takes', 'person', 'size')})

def summary(rows):
    still, moved = [r for r in rows if r['ratio'] == 1], [r for r in rows if r['ratio'] != 1]
    minutes, tries = sum(r['minutes'] for r in still), sum(len(r['tries']) for r in still)
    right = lambda r: bool(r['tries']) and r['tries'][0][1] == (1 if r['ratio'] > 1 else -1)
    wrong = sum(t[1] != (1 if r['ratio'] > 1 else -1) for r in moved for t in r['tries'])
    late = [(r['tries'][0][0] - r['go']) / 1000 for r in moved if right(r)]
    share = lambda g: f'{sum(map(right, g))} of {len(g)}'
    return (f'{tries} in {minutes:.0f} min: {tries / max(minutes, 1e-6):.2f}', *(share([r for r in moved if r['case'].endswith(str(k))]) for k in (1, 2, 4)), wrong,
            '{:.1f} / {:.1f}'.format(*np.quantile(late, (.5, .9))) if late else '-', f'{np.mean([r["sizes"] for r in rows]):.2f}')

def main():
    folder, tables = sys.argv[1], [a for a in sys.argv[2:] if '=' not in a] or ['rule']
    base = Rule(**{k: type(getattr(Rule(), k))(v) for k, v in (a.split('=') for a in sys.argv[2:] if '=' in a)})
    names = sorted(glob.glob(folder.rstrip('/') + '/*.npz'))
    sweeps = dict(rule=[{}], **{n: [{n: v} for v in l] for n, l in dict(limit=(11, 24, 34), unlike=(55, 82, 137), least=(9, 17, 26, 35), contrast=(3, 5, 12), times=(1, 2, 4), alike=(0, 700),
                  calm=(1, 3), pause=(1500, 5000), renew=(99,), search=(200, 1500), noise=(1., 2., 4.)).items()})
    with multiprocessing.Pool(int(os.environ.get('JOBS', 5))) as pool:
        print('| rule | false tries, a minute | 1 noticed | 2 | 4 | tries the wrong way | after s, median / 90 % | sizes read a frame |\n|---|---|---|---|---|---|---|---|')
        for t in tables:
            for change in sweeps.get(t, [{}]):
                rows = pool.map(run, [(n, dataclasses.replace(base, **change)) for n in names], 4)
                print('|', ' '.join(f'{k} {v}' for k, v in change.items()) or 'as chosen', '|', ' | '.join(map(str, summary(rows))), '|', flush=True)
            if t == 'cases':
                for c in sorted({r['case'] for r in rows}):
                    g = [r for r in rows if r['case'] == c]
                    print('|', c, '|', ' | '.join(map(str, summary(g))), '|', *[f'{r["name"]}({r["d0"]:.1f} m, {r["size"]:.0f} px){r["tries"]}' for r in g if r['ratio'] == 1 and r['tries']])
            if t == 'missed':
                for r in rows:
                    if r['ratio'] != 1 and not r['tries'] and r['case'][-1] in '24':
                        print(f'{r["name"]} {r["d0"]:.1f} m, {r["ratio"]:.2f}, {r["size"]:.0f} px, {r["why"]}')
            if t == 'size':                         # by how much the size changed; how much of the time something could be said
                for lo, hi in ((0, 10), (10, 20), (20, 40), (40, 200)):
                    g = [r for r in rows if r['ratio'] != 1 and lo <= 100 * (max(r['ratio'], 1 / r['ratio']) - 1) < hi]
                    for what, k in (('all', lambda r: True), ('drawn', lambda r: 'place' not in r['case']), ('photo', lambda r: 'place' in r['case']),
                                    ('nearer', lambda r: r['ratio'] > 1), ('away', lambda r: r['ratio'] < 1)):
                        h = [r for r in g if k(r)]
                        late = [(r['tries'][0][0] - r['go']) / 1000 for r in h if r['tries']]
                        print(f'| {lo} to {hi} % | {what} | {len(late)} of {len(h)} | {np.median(late or [np.nan]):.1f} s | silent {np.mean([r["speaks"] < .3 for r in h]):.0%}')
                for c in sorted({r['case'] for r in rows}):
                    print('|', c, f'| {np.mean([r["speaks"] for r in rows if r["case"] == c]):.0%} of the time there is an answer |')
            if t == 'distance':
                for lo, hi in ((0, 1.4), (1.4, 2.8), (2.8, 5.6), (5.6, 12)):
                    print('|', f'{lo} to {hi} m', '|', ' | '.join(map(str, summary([r for r in rows if lo <= r['d0'] < hi]))), '|')

if __name__ == '__main__':
    main()
