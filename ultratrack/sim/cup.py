"""A plain subject with a background far behind, for the original focus point choice (ultratrack/sim/point_choice.py).

Everything here is MODELLED: a subject a few focus points wide at one distance, a flat background, points on the edge
that measure something in between, and points without a valid measurement (their share is a parameter: how often this
happens in the camera is unknown). The follower is assumed to know the subject's centre unless a case says otherwise;
a lost one keeps its last point, finds a subject hidden for less than RESTART ms again, and otherwise restarts at the
point the choice reported last (as ultratrack/sim/session.py does).
"""
import dataclasses, os, sys
from multiprocessing import Pool
import numpy as np
import point_choice as pc
from point_choice import Choice, POINTS, COLS, ROWS
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scene'))
from hand import Hand

DEPTH = pc.DEPTH                                # one depth of field in position units; larger position = nearer
NEAR, NEARER = 2000, 2000 + 20 * DEPTH          # the subject; something that passes in front of it
VALID, NONE = 0, 2
FRAME = 1000 / 60
RESTART = 500                                   # ms: 30 live-view frames at 60 frames/s

class Scene:
    def __init__(s, width=3.5, height=3.5, center=(6, 3), separation=15, noise=0.5, near=NEAR):
        s.size, s.center, s.separation, s.noise, s.near = (width, height), center, separation, noise, near

    def cover(s, p):
        """Share of the point's area (one grid step wide) that lies on the subject."""
        part = 1.0
        for v, c, n in zip(p, s.center, s.size):
            part *= min(max(min(v + .5, c + n / 2) - max(v - .5, c - n / 2), 0), 1)
        return part

    def measure(s, record, rng, invalid=None, invalid_back=None, hollow=False, wrong=None):
        """{point: (quality, position)}. An edge point gives any distance between the two.
        hollow: a plain subject, points wholly on it have no valid measurement.
        wrong: {point: 'back' or 'random'}: valid, but with the background's distance, or with any."""
        noise, mix = rng.normal(0, s.noise * DEPTH, len(POINTS)), rng.random(len(POINTS))
        out, far = {}, NEAR - s.separation * DEPTH
        for p, n, m in zip(POINTS, noise, mix):
            c = s.cover(p)
            pos = s.near if c > .99 else far if c < .01 else far + m * (s.near - far)
            if wrong and wrong.get(p):                      # the background, or up to 20 depths nearer than the subject
                pos = far if wrong[p] == 'back' else far + (m * 7919 % 1) * (s.near + 20 * DEPTH - far)
            bad = (invalid if c >= .5 else invalid_back) or {}
            out[p] = (NONE, 0) if bad.get(p) or hollow and c > .99 else (VALID, int(pos + n))
        return out

PER_DEGREE = 17 / 44.8               # focus points, 35 mm

def movement(camera, seed, seconds):
    """The subject's centre per live-view frame, in focus points. Hand-held: a new turn every 1.5 s, peak 8-33 degrees/s
    (measured on a hand-held camera: median 8 over all frames, 90 % under 33), up to 2 points to the side and 0.6 up or down.
    'hand' and 'still' have the even tremor (Hand.even: closest to the calm part of what was measured); 'rough' and
    'rough still' add jolts (Hand.tremor, version 2, about twice as rough as holding still)."""
    rng, n = np.random.default_rng((seed, 9)), int(seconds * 60)
    t = np.arange(n) * FRAME / 1000
    if camera == 'smooth':
        a, b = rng.uniform(0, 2 * np.pi, 2)
        return np.stack([6 + 2 * np.sin(2 * t + a), 3 + .6 * np.sin(1.3 * t + b)], 1)
    at = np.array((6., 3.)) + rng.uniform(-.5, .5, 2)
    jolts = Hand(f'press {seed}').jolt if camera.startswith('rough') else lambda t: ((0, 0, 0), None)
    if camera == 'fixed':
        return np.tile(at, (n, 1))
    waves, out, piece, hand, go = Hand(f'press {seed}').waves, [], None, None, np.zeros(2)
    for now in t:
        if int(now / 1.5) != piece:
            piece, at = int(now / 1.5), at + go
            aim = np.array((6 + rng.uniform(-2, 2), 3 + rng.uniform(-.6, .6)))
            go = aim - at if camera in ('hand', 'rough') else np.zeros(2)
            hand = Hand(f'press {seed} {piece}', np.hypot(*go) / PER_DEGREE, rng.uniform(8, 33))
            start = piece * 1.5                             # the tremor goes on from one turn to the next
            hand.waves = [[[(w, ph + w * start, a) for w, ph, a in band] for band in axis] for axis in waves]
        yaw, pitch, roll = np.add(hand.even(now - start), jolts(now)[0])
        p = at + go * hand.progress(now - start) + np.array((yaw, pitch)) * PER_DEGREE
        d, roll = p - (6, 3), np.radians(roll)
        out.append((6 + d[0] * np.cos(roll) - d[1] * np.sin(roll), 3 + d[0] * np.sin(roll) + d[1] * np.cos(roll)))
    return np.array(out)

class Gaps:
    """Which points have no valid measurement: a share of the records, `length` records at a time on average."""
    def __init__(s, share, length, rng):
        s.rng, s.share, s.length = rng, share, max(length, 1 / (1 - share) if share < 1 else 1)
        s.bad = None

    def next(s):
        x = s.rng.random(len(POINTS))
        if s.bad is None or s.share >= 1:
            s.bad = x < s.share
        else:
            leave = 1 / s.length
            enter = leave * s.share / (1 - s.share)
            s.bad = np.where(s.bad, x >= leave, x < enter)
        return dict(zip(POINTS, s.bad))

@dataclasses.dataclass(frozen=True)
class Case:
    invalid: float = 0.0        # share of subject points without a valid measurement
    length: float = 1           # how many records that lasts on average (1: every record anew, as far as possible)
    invalid_back: float = 0.0   # the same for the background
    separation: float = 15      # subject to background, in depths of field
    noise: float = 0.5          # of every distance, in depths of field
    width: float = 3.5
    height: float = 3.5
    off: tuple = (0, 0)         # the follower's point minus the subject's
    lost: bool = False          # the follower never reports 'found' (its last point stays)
    hollow: bool = False        # plain subject: from record 15 on, points wholly on it have no valid measurement
    speed: float = 0            # subject towards the camera, depths of field per second, from record 30 on, 60 at most
    hidden: tuple = ()          # records in which something nearer covers the whole window; the follower is lost then
    follower_from: tuple = ()   # (record, point): until this record the follower is on that point (a wrong start)
    follower_to: tuple = ()     # (record, point): from this record on it is on that point (a new subject)
    dt: float = 33.3            # ms between measurements, ASSUMED
    camera: str = 'hand'        # see movement()
    seed: int = 0

@dataclasses.dataclass
class Run:
    case: Case
    inputs: list
    chosen: list
    where: list                 # per record: subject, edge (less than half on it), background, none
    drawn: list                 # the same for the boxes on the screen (the best place of any box)
    jumps: list                 # distance in points between the box and the follower
    right: list                 # the tracker accepted a distance within 2 depths of the target's true one
    scenes: list                # per record
    parts: list                 # (score parts of the winner, of the best subject point) in records on the background

def place_at(run, i, p):
    return place(run.scenes[i], p)

def place(scene, p):
    c = scene.cover(p)
    return 'subject' if c >= .5 else 'edge' if c > .01 else 'background'

def run(case, records=300, prevention=None, tuning=None, explain=False):
    import prevent
    rng = np.random.default_rng(case.seed)
    noise = np.random.default_rng((case.seed, 1))
    gaps, back = Gaps(case.invalid, case.length, rng), Gaps(case.invalid_back, case.length, np.random.default_rng((case.seed, 2)))
    c = Choice(tuning, prevent.make(prevention))
    path = movement(case.camera, case.seed, records * case.dt / 1000 + 1)
    out, drawn, f, off = Run(case, [], [], [], [], [], [], [], []), 'none', None, np.array(case.off)
    for i in range(records):
        t = i * case.dt / 1000
        center = path[round(i * case.dt / FRAME)]
        near = NEAR + DEPTH * min(case.speed * max(t - 30 * case.dt / 1000, 0), 60)
        scene = Scene(case.width, case.height, center, case.separation, case.noise, near)
        points = scene.measure(i, noise, gaps.next(), back.next(), case.hollow and i >= 15)
        hidden = bool(case.hidden) and case.hidden[0] <= i < case.hidden[1]
        if hidden:
            points = {p: (VALID, int(NEARER + noise.normal(0, case.noise * DEPTH))) for p in POINTS}
        if case.hidden and i == case.hidden[1] and (i - case.hidden[0]) * case.dt >= RESTART:
            f = c.last.point                            # restart; it then follows whatever is there
            off = np.array(f) - np.round(center).astype(int) if place(scene, f) == 'subject' else None
        elif not (f and (hidden or case.lost)) and off is not None:
            f = tuple(int(v) for v in np.clip(np.round(center).astype(int) + off, 0, (COLS - 1, ROWS - 1)))
        if case.follower_from and i < case.follower_from[0]:
            f = case.follower_from[1]
        if case.follower_to and i >= case.follower_to[0]:
            f = case.follower_to[1]
        r = c.step(int(1000 + i * case.dt), points, f, lost=case.lost or hidden)
        here = place(scene, r.point) if r.valid else 'none'
        if r.ok == 1 or not r.boxes:                    # otherwise the old group stays
            places = {place(scene, b) for b in r.boxes}
            drawn = next((w for w in ('subject', 'edge', 'background') if w in places), 'none')
        out.inputs.append((f, tuple(points.values()))); out.scenes.append(scene)
        out.chosen.append(r); out.where.append(here); out.drawn.append(drawn)
        target = NEAR - case.separation * DEPTH if case.follower_to and i >= case.follower_to[0] else near
        out.right.append(r.valid and r.state in (0, 3) and abs(r.distance - target) <= 2 * DEPTH)
        out.jumps.append(max(abs(r.point[0] - f[0]), abs(r.point[1] - f[1])))
        if explain and here == 'background' and i:
            sc, cand = c.scores(), c.window_points(pc.window(f))
            subj = [k for k in sc if place(scene, cand[k]) == 'subject']
            best = max(subj, key=lambda k: sum(sc[k].values())) if subj else None
            out.parts.append((sc[r.index], sc.get(best), points[f][0] < 2))
    return out

def spells(where, what):
    """Lengths (records) of the runs of `what`, and how many of them started from something else."""
    x = np.r_[0, [w == what for w in where], 0].astype(int)
    return np.diff(np.flatnonzero(np.diff(x)))[::2]

def summary(runs, skip=15):
    """back/edge/nothing: where the chosen point is; box ...: what is drawn; hops and ms: choice on the background."""
    dt, n = runs[0].case.dt, sum(len(r.drawn) - skip for r in runs)
    off = np.concatenate([spells(r.where[skip:], 'background') for r in runs]) * dt
    pct = lambda what, field='drawn': 100 * sum(getattr(r, field)[skip:].count(what) for r in runs) / n
    return {'back %': pct('background', 'where'), 'edge %': pct('edge', 'where'), 'nothing %': pct('none', 'where'),
            'box back %': pct('background'), 'box edge %': pct('edge'), 'no box %': pct('none'),
            'right %': 100 * sum(sum(r.right[skip:]) for r in runs) / n, 'hops/s': len(off) / (n * dt / 1000), 'median ms': float(np.median(off)) if len(off) else 0,
            '90% ms': float(np.percentile(off, 90)) if len(off) else 0, 'longest ms': float(off.max()) if len(off) else 0}

def recovery(r, event):
    """ms from record `event` until the used distance is right five times in a row, or None."""
    for i in range(event, len(r.right) - 5):
        if all(r.right[i:i + 5]):
            return (i - event) * r.case.dt
    return None

def _job(a):
    return run(a[0], a[1], a[2], a[3])

def sweep(rows, seeds=60, records=200, first_seed=100, processes=4):
    """rows: [(label, Case, prevention, tuning)] -> [(label, summary)]. The same seeds give the same input."""
    jobs = [(dataclasses.replace(c, seed=first_seed + i), records, p, t) for _, c, p, t in rows for i in range(seeds)]
    with Pool(processes) as pool:
        res = pool.map(_job, jobs, chunksize=2)
    out = []
    for k, (label, c, *_) in enumerate(rows):
        runs = res[k * seeds:(k + 1) * seeds]
        s = summary(runs)
        event = c.hidden[1] if c.hidden else c.follower_from[0] if c.follower_from else c.follower_to[0] if c.follower_to else 0
        if event:                               # median and worst time until it is right again; -1: never
            late = [recovery(r, event) for r in runs]
            late = [1e9 if v is None else v for v in late]
            s['never'] = late.count(1e9)
            s['again ms'], s['worst'] = (v if v < 1e8 else -1 for v in (float(np.median(late)), max(late)))
        out.append((label, s))
    return out

def show(rows):
    keys = list(max((s for _, s in rows), key=len))
    print(f'{"":44}' + ' '.join(f'{k:>10}' for k in keys))
    for label, s in rows:
        print(f'{label:44}' + ' '.join(f'{s.get(k, 0):10.1f}' for k in keys), flush=True)

def cases():
    C = Case
    rows = [(f'invalid {p:.0%}, anew each record', C(invalid=p)) for p in (0, .3, .5, .7, .8, .9, 1)]
    rows += [(f'invalid {p:.0%}, 10 records at a time', C(invalid=p, length=10)) for p in (.3, .5, .6, .7, .8, .9)]
    rows += [('plain subject (only its edges measure)', C(hollow=True)),
             ('plain subject, edges 50 % invalid', C(hollow=True, invalid=.5, length=10)),
             ('control: fixed camera, invalid 0%', C(camera='fixed')), ('control: fixed camera, invalid 70%', C(camera='fixed', invalid=.7, length=10)),
             ('control: even turning, invalid 70%', C(camera='smooth', invalid=.7, length=10)),
             ('no noise', C(noise=0.05)), ('invalid 50%, almost no noise', C(noise=0.05, invalid=.5, length=10))]
    for p in (0, .3, .7):
        rows += [(f'invalid {p:.0%}, follower 1 point off', C(invalid=p, length=10, off=(1, 0))),
                 (f'invalid {p:.0%}, follower 2 points off', C(invalid=p, length=10, off=(2, 0))),
                 (f'invalid {p:.0%}, follower lost', C(invalid=p, length=10, lost=True))]
    for p in (.3, .7):
        rows += [(f'invalid {p:.0%}, background 80 % invalid', C(invalid=p, length=10, invalid_back=.8)),
                 (f'invalid {p:.0%}, background 4 depths behind', C(invalid=p, length=10, separation=4)),
                 (f'invalid {p:.0%}, background 40 depths behind', C(invalid=p, length=10, separation=40)),
                 (f'invalid {p:.0%}, noise 2 depths', C(invalid=p, length=10, noise=2)),
                 (f'invalid {p:.0%}, subject 2.5 points', C(invalid=p, length=10, width=2.5, height=2.5))]
    return [(l, c, None, None) for l, c in rows]

STUCK = [('invalid 50 %', Case(invalid=.5, length=10)), ('invalid 70 %', Case(invalid=.7, length=10)),
         ('invalid 70 %, back 40 depths', Case(invalid=.7, length=10, separation=40)),
         ('invalid 90 %', Case(invalid=.9, length=10)), ('invalid 100 %', Case(invalid=1)),
         ('follower 2 off', Case(off=(2, 0)))]

def slow():
    """The same share of invalid points when the camera measures more slowly (dim light?)."""
    return [(f'invalid {p:.0%}, every {dt:.0f} ms', Case(invalid=p, length=2, dt=dt), None, None)
            for p in (.5, .7, .9) for dt in (16.7, 33.3, 100, 300)]

def causes():
    """One rule changed at a time."""
    import prevent
    rules = [('stock', None, None), ('no follower weight 506d/c', None, {0x506d: 0, 0x506c: 0}),
             ('no cluster weights 5066-8', None, {0x5066: 0, 0x5067: 0, 0x5068: 0}),
             ('no distance weights 5060-5', None, {0x5060 + i: 0 for i in range(6)}),
             ('invalid follower point competes', 'follower competes', None),
             ('group filter off 5c43', None, {0x5c43: 0})]
    return [(f'{l} | {r}', c, p, t) for l, c in STUCK for r, p, t in rules]

def compare():
    import prevent
    ways = [('stock', None, None), ('a hold', 'hold', None), ('a hold 700 ms', 'hold 700 ms', None),
            ('b distance 8', 'distance', None),
            ('b distance 8, if follower invalid', 'distance unless follower valid', None),
            ('c 5069 = 40', None, prevent.CENTRE_WEIGHT)]
    return [(f'{l} | {r}', c, p, t) for l, c in STUCK + HURT for r, p, t in ways]

def combined():
    """(b) only while the follower's point is invalid, and the centre weight, on seeds not used for the comparison."""
    import prevent
    ways = [('stock', None, None), ('b, if follower invalid + c 5069', 'distance unless follower valid', prevent.CENTRE_WEIGHT)]
    return [(f'{l} | {r}', c, p, t) for l, c in STUCK + HURT for r, p, t in ways]

HURT = [('hidden 0.3 s', Case(invalid=.3, length=10, hidden=(60, 70))),
        ('hidden 1 s', Case(invalid=.3, length=10, hidden=(60, 90))),
        ('approach 12 depths/s', Case(invalid=.3, length=10, speed=12)),
        ('approach 50 depths/s', Case(invalid=.3, length=10, speed=50)),
        ('first point on background', Case(invalid=.3, length=10, follower_from=(8, (10, 3)))),
        ('new subject', Case(invalid=.3, length=10, follower_to=(60, (11, 3))))]

if __name__ == '__main__':
    ways = {'cases': cases, 'causes': causes, 'slow': slow, 'compare': compare, 'combined': combined}
    what = sys.argv[1] if len(sys.argv) > 1 else 'cases'
    show(sweep(ways[what](), 40, first_seed=500 if what == 'combined' else 100))
