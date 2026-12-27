#!/usr/bin/env python3
"""Small subjects: from which size are they followed, and is the focus on them?

  small.py [--sizes 12,16,24,32,48] [--seeds 800-807] [--cases still:low,...] [--versions stock,movement,...] [--readings likely]
  small.py areas                  what the original code measures for a request (areas() below)

Following: the original follower in Unicorn. 'fine:R' = its own finest step (640x480 working picture, template 16x16 px instead of
32x32) with a search radius of R px around the place that the movement of the picture predicts (variants.Movement).
'local' = class Local below, new. 'cost' in the tables is the original search or Local's estimate, without the whole picture's movement.
Focus: ultratrack/sim/readings.py's model, asked at the place the follower reports, for three ways to measure:
  point  the AF point under that place, 45x45 px, as now              parts  the same measurement, only the strips at that place
  small  an area of its own around that place, 27x27 px (27 is the least width the firmware allows), 'low' 27x15,
         'tiny' 15x15: only with the least width (id 0x11366) lowered from 42 to 24 samples
The tracker never sees the truth; that is only used for the marks. All scenes are synthetic.
"""
import argparse, collections, importlib.util, multiprocessing, os, struct, sys, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'rebuild'), os.path.join(HERE, '..', 'scene')]
import birds, chase, hand, point_choice as pc, readings, score, session, tracker, variants, worlds

SIZES, STEP, FRAMES, PX = (12, 16, 24, 32, 48), 1000 / 30, 50, birds.PX
FRONT, BACK = 2000, 2000 - 15 * pc.DEPTH            # focus positions: background 15 depths of field (f/2) behind the subject
RIGHT = 3 * pc.DEPTH                                # within one depth of field at f/2.8
RADIUS = 0x1662a                                    # follower's search radius at size step 4, working pixels
#          background, contrast of the subject's own texture (below 1: also 35 levels lighter or darker)
CONTRAST = {'low': ('hard', 1.0), 'middle': ('hard', .3), 'high': ('plain', .3)}
CASES = [f'{m}:{c}' for m in ('still', 'moving') for c in CONTRAST] + ['bird:clear', 'bird:trees']
WAYS = 'point', 'parts', 'small', 'low', 'tiny'

# --- what the firmware measures --------------------------------------------------------------------
Area = collections.namedtuple('Area', 'col row id x y width height strips')     # sensor pixels, y in rows of the readout

def areas(mode=5, centre=(6, 3), size=2, readout=1, cfg=None, rect=None):
    """The areas that the original 0x18aa56c lays out for one measurement. mode: AF area mode (5 Wide/Tracking, 6 single point), size:
    index of the single point's size (0 = 50 %, 2 = 100 %), readout: 1 = every 2nd row, 35 = every 4th, rect: (x, y, height, width) asked for."""
    e, ask, out = tracker.Emulator(cfg), 0x70000000, 0x70002000
    e.uc.mem_map(ask, 0x20000)
    for at, fmt, *v in ((0, '2B', 0, mode), (4, '2I', 5, 5), (0x1c, '2I', *centre), (0x24, 'I', size), (0x28, 'B', readout), (0x3c, '2H', 2, 3),
                        *(((0x52, 'B', 1), (0x54, '4I', *rect)) if rect else ())):
        e.uc.mem_write(ask + at, struct.pack('<' + fmt, *v))
    e.call(0x18aa56c, ask, out)
    found = []
    for i in range(e.read(out + 2, 'B')):
        a = out + i * 0x1dc
        f = struct.unpack('<10I', e.uc.mem_read(a + 0x5c8, 40))
        found.append(Area(e.read(a + 0x460, 'h'), e.read(a + 0x462, 'h'), e.read(a + 0x464, 'I'), f[0], f[1], f[9], 4 * f[8], f[1:8:2]))
    return found

# --- scenes ----------------------------------------------------------------------------------------
class Scene:
    """frames: [chase.Frame]; picture(i), positions(i): without noise, for the readings (None for birds)."""
    def __init__(s, case, size, seed):
        kind, what = case.split(':')
        s.size, s.world = size, None
        if kind == 'bird':
            s.frames = birds.frames(seed, what, size, FRAMES * STEP)
            return
        rng, h = np.random.default_rng((seed, 31)), hand.Hand(seed, 10 if kind == 'still' else 0, 60)
        aim, way = rng.uniform(-3, 3, 2), rng.uniform(0, 2 * np.pi)
        own = 3 / STEP * np.array([np.cos(way), .4 * np.sin(way)]) if kind == 'moving' else np.zeros(2)     # 3 px a frame
        first = np.array(h.at(-.2)[:2])
        shake = lambda t: (np.array(h.at(t / 1000 - .2)[:2]) - first) * PX
        background, contrast = CONTRAST[what]
        s.world = worlds.World(seed, background, camera=lambda t: tuple(shake(t) + own * t), subject=lambda t: tuple(np.array([320, 240]) + aim + own * t),
                               size=size, exposure=4., contrast=contrast)
        s.times = [k * STEP for k in range(FRAMES)]
        s.frames = [s.world.frame(t) for t in s.times]

    def picture(s, i):
        return np.clip(s.world._render(s.times[i]), 0, 255).astype(np.uint8)

    def positions(s, i):
        f = s.frames[i]
        return readings.from_surfaces([(f.x, f.y, f.size, f.size, FRONT)], BACK)

# --- following -------------------------------------------------------------------------------------
def follow(frames, version, count=True):
    """[(x, y, found)] per frame and the original code's instructions per frame (0 without count, which is several times faster)."""
    if version == 'local':
        c, out, cost = Local(frames[0].image, session.point_xy((6, 3))), [], [0]
        out.append((*c.at, True))
        for f in frames[1:]:
            out.append(c.step(f.image))
            cost.append(c.cost)
        return out, cost
    name, _, radius = version.partition(':')
    cfg, step = ({RADIUS: int(radius or 30)}, 4) if name == 'fine' else ({}, None)
    c = session.Camera(prototype=None if name == 'stock' else variants.Movement(), cfg_overrides=cfg, size_step=step, count=count)
    r = [c.live_frame(f) for f in frames]
    return [(k.x, k.y, not k.lost) for k in r], [k.instructions for k in r]

class Local:
    """A small search of its own, only around the subject, in the 640x480 picture (brightness only).
    1. The movement of the scene next to the subject: a ring around it, compared with the last frame near the whole picture's movement.
    2. The subject: 24x24 px weighted towards the middle, searched near scene + own movement so far, coarse then fine, against the last
       look and the first one. A far place must be clearly better (FAR).
    3. The weights: a pixel that moved with the scene while the subject did not is background and loses its weight.
    It never says that it lost the subject: that part is not built."""
    N, RING, REACH, NEAR, FAR, SIGMA = 12, 40, 16, 5, .12, 5.
    def __init__(s, first, start):
        s.global_, s.last = variants.Movement(), None
        s.at, s.own = np.array(start, float), np.zeros(2)
        r = np.arange(-s.N, s.N) + .5
        s.prior = np.exp(-(r[:, None] ** 2 + r[None] ** 2) / 2 / s.SIGMA ** 2)
        s.weight, s.apart = s.prior.copy(), np.zeros((2 * s.N, 2 * s.N))
        s.new(first)
        s.first = s.look = s.cut(s.last, s.at)

    def new(s, image):
        s.small, s.before = s.global_.shrink(image), getattr(s, 'small', None)
        s.previous, s.last = s.last, chase.to_ycc(image)[..., 0].astype(np.float32)

    @staticmethod
    def cut(a, at, n=N):
        x, y = (int(round(k)) for k in at)
        x, y = min(max(x, n), chase.W - n), min(max(y, n), chase.H - n)
        return a[y - n:y + n, x - n:x + n]

    def scene(s, guess):
        """(movement of the ring, whether it has enough detail to tell)"""
        n, best = s.RING, (np.inf, guess)
        ring = np.ones((2 * n, 2 * n), bool)
        ring[n - 14:n + 14, n - 14:n + 14] = False
        old, ring = s.cut(s.previous, s.at, n), ring.copy()
        for step, reach in ((2, 6), (1, 1)):
            middle, take = best[1], ring.copy()
            keep = np.zeros_like(ring); keep[::3, ::3] = True       # every ninth pixel
            take &= keep
            for dy in range(-reach, reach + 1, step):
                for dx in range(-reach, reach + 1, step):
                    d = middle + (dx, dy)
                    e = np.abs(s.cut(s.last, s.at + d, n)[take] - old[take]).mean() + .001 * np.hypot(dx, dy)
                    s.cost += take.sum() * 1.5
                    best = min(best, (e, d), key=lambda k: k[0])
        return np.round(best[1]), old[ring].std() > 6

    def step(s, image):
        s.new(image)
        s.cost = 0
        guess = np.round(s.global_.estimate(s.before, s.small))
        moved, sure = s.scene(guess)
        if not sure:                            # an empty sky: nothing to go by but the subject's own path
            moved = np.zeros(2)
        middle, w = np.round(moved + s.own), s.weight
        scale = max(np.sqrt((w * (s.first - (w * s.first).sum() / w.sum()) ** 2).sum() / w.sum()), 4)
        def differs(d, k):
            p = s.cut(s.last, s.at + d)[::k, ::k]
            s.cost += 2 * p.size * 1.5
            e = sum(share * (w[::k, ::k] * np.abs(p - t[::k, ::k])).sum() for share, t in ((.6, s.look), (.4, s.first))) / w[::k, ::k].sum()
            return e / scale + s.FAR * np.hypot(*(d - middle)) / 10
        r = range(-s.REACH if not sure else -8, (s.REACH if not sure else 8) + 1, 2)
        best = min((middle + (dx, dy) for dy in r for dx in r), key=lambda d: differs(d, 2))
        best = min((best + (dx, dy) for dy in range(-2, 3) for dx in range(-2, 3)), key=lambda d: differs(d, 1))
        if sure and np.hypot(*(best - moved)) >= 2:
            scene = np.abs(s.cut(s.last, s.at + moved) - s.cut(s.previous, s.at))
            subject = np.abs(s.cut(s.last, s.at + best) - s.look)
            s.apart = .8 * s.apart + np.clip(scene - subject, -20, 20)
            s.weight = s.prior * np.clip(.5 + s.apart / 20, .05, 1)
        # the old path without the subject's: how it moves against the scene, or in the picture if there is none
        s.own = .6 * s.own + .4 * (best - (moved if sure else 0))
        s.at = np.clip(s.at + best, (s.N, s.N + chase.BAND), (chase.W - s.N, chase.H - s.N - chase.BAND))
        s.look = s.cut(s.last, s.at)
        return float(s.at[0]), float(s.at[1]), True

# --- focus -----------------------------------------------------------------------------------------
def model(width, height, count):
    """ultratrack/sim/readings.py once more, for `count` areas of another size (the original module stays as it is)."""
    spec = importlib.util.spec_from_file_location(f'readings_{width}x{height}', readings.__file__)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    m.AREA, m.EDGES = width, np.linspace(0, height, m.STRIPS + 1).astype(int)
    m.pc = types.SimpleNamespace(POINTS=range(count), UNIT=pc.UNIT, DEPTH=pc.DEPTH)
    m.X0 = m.Y0 = np.zeros(count, int)
    return m

def some_parts(defocus, valid, strips):
    """One reading from the strips that lie on the subject: the nearest group without a gap, of at least half the usable parts."""
    d = np.sort(defocus[:, strips][valid[:, strips]])[::-1]
    if len(d) < 2:
        return None
    for g in np.split(d, np.flatnonzero(-np.diff(d) >= readings.GAP) + 1):
        if 2 * len(g) >= len(d):
            return float(g.mean())
    return float(np.median(d))

def focus(scene, places, way, setting='likely', seed=0):
    """Per frame the distance read, relative to the subject, in depths of field; None: no reading."""
    shape = {'small': (27, 27), 'low': (27, 15), 'tiny': (15, 15)}.get(way, (45, 45))
    c = readings.SETTINGS[setting]
    m = model(*shape, 1)
    m.SETTINGS = {setting: m.Setting(c.counts, c.light * shape[1] / 45, c.delay, c.exposure, c.failing)}       # fewer rows: less light
    speed = lambda t: np.subtract(scene.world.camera(t + 1), scene.world.camera(t))
    r = m.Readings(scene.times, scene.picture, scene.positions, setting, seed, FRONT, speed)
    out = []
    for t in scene.times:
        i = r.seen(t)
        x, y, found = places[i]
        if way in ('point', 'parts'):
            cx, cy = pc.point_xy(session.nearest_point(x, y))
        else:
            cx, cy = x, y
        m.X0, m.Y0 = np.array([int(round(cx)) - shape[0] // 2]), np.array([int(round(cy)) - shape[1] // 2])
        d, valid, whole = r.parts(t)
        if way == 'parts':
            edges = m.Y0[0] + m.EDGES
            on = [k for k in range(4) if edges[k] < y + 8 and edges[k + 1] > y - 8]
            v = some_parts(d[0], valid[0], on) if on else None
        else:
            v = m.combine(d[0], valid[0], None if np.isnan(whole[0]) else whole[0])[0]
        fails = np.random.default_rng((seed, 14, int(t / 165))).random() < c.failing
        out.append(None if v is None or fails or not found else v / pc.DEPTH)
    return out

def marks(errors, on):
    """Focus held from the last reading. share right; share on the background's side; jumps per s; readings per frame; spread of the
    readings while the follower is on the subject."""
    now, right, behind, jumps, spread = None, 0, 0, 0, []
    for e, o in zip(errors, on):
        if e is not None:
            jumps += now is not None and abs(e - now) > RIGHT / pc.DEPTH
            now = e
            if o and abs(e) < 6:
                spread.append(e)
        right += now is not None and abs(now) <= RIGHT / pc.DEPTH and o
        behind += now is not None and now < -RIGHT / pc.DEPTH
    n = len(errors)
    return dict(right=right / n, behind=behind / n, jumps=jumps / n * 1000 / STEP, read=sum(e is not None for e in errors) / n,
                spread=float(np.std(spread)) if len(spread) > 3 else np.nan)

# --- bench -----------------------------------------------------------------------------------------
def run(job):
    case, size, seed, versions, setting, count = job
    scene, out = Scene(case, size, seed), {}
    for v in versions:
        places, cost = follow(scene.frames, v, count)
        seen = [score.Seen(f.time, f.x, f.y, f.size, f.visible, p[:2], p[2]) for f, p in zip(scene.frames, places)][1:]
        on = [p[2] and np.hypot(p[0] - f.x, p[1] - f.y) <= min(f.size / 2, score.LIMIT) for f, p in zip(scene.frames, places)]
        m = dict(outcome=score.score(seen).outcome, on=float(np.mean(on)), cost=float(np.median(cost[2:])) / 1e6, dearest=max(cost[2:]) / 1e6)
        if scene.world:
            m['focus'] = {w: marks(focus(scene, places, w, setting, seed), on) for w in WAYS}
        out[v] = m
    return case, size, out

def _mean(v):
    v = [x for x in v if not np.isnan(x)]
    return np.mean(v) if v else np.nan

def tables(results, versions):
    rows = collections.defaultdict(list)
    for case, size, out in results:
        rows[case, size].append(out)
    order = sorted(rows, key=lambda k: (CASES.index(k[0]), k[1]))
    text = ['Following: runs that end on the subject / runs, % of the frames on it; instructions of the original search, median and dearest frame, millions',
            f'{"":20}' + ''.join(f'{v:>22}' for v in versions)]
    for k in order:
        r = rows[k]
        text.append(f'{k[0]:15}{k[1]:3}  ' + ''.join(
            f'{sum(x[v]["outcome"] in ("kept", "back") for x in r):5}/{len(r)} {100 * np.mean([x[v]["on"] for x in r]):3.0f} '
            f'{np.median([x[v]["cost"] for x in r]):5.2f} {max(x[v]["dearest"] for x in r):4.1f}'.rjust(22) for v in versions))
    text += ['', 'Focus: % of the time right / % behind the subject / jumps per s / spread of the readings (depths of field at f/2)',
             f'{"":28}' + ''.join(f'{w:>22}' for w in WAYS)]
    for k in order:
        for v in versions:
            r = [x[v]['focus'] for x in rows[k] if 'focus' in x[v]]
            if r:
                text.append(f'{k[0]:14}{k[1]:3} {v:10}' + ''.join(
                    (f'{100 * np.mean([x[w]["right"] for x in r]):3.0f}/{100 * np.mean([x[w]["behind"] for x in r]):3.0f}/'
                     f'{np.mean([x[w]["jumps"] for x in r]):4.1f}/{_mean([x[w]["spread"] for x in r]):4.1f}').rjust(22) for w in WAYS))
    return '\n'.join(text)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', nargs='?', choices=('bench', 'areas'), default='bench')
    ap.add_argument('--sizes', default=','.join(map(str, SIZES)))
    ap.add_argument('--seeds', default='800-807')
    ap.add_argument('--cases', default=','.join(CASES))
    ap.add_argument('--versions', default='stock,movement,fine:30')
    ap.add_argument('--readings', default='likely', choices=list(readings.SETTINGS))
    ap.add_argument('--count', action='store_true', help='count instructions; slow')
    a = ap.parse_args(argv)
    if a.what == 'areas':
        for label, kw in (('Wide/Tracking', {}), ('the same, id 0x5d41 = 4', dict(cfg={0x5d41: 4})), ('single point 50 %', dict(mode=6, centre=(12, 6), size=0)),
                          ('single point 100 %', dict(mode=6, centre=(12, 6))), ('an area of its own, 160 px', dict(rect=(3000, 2000, 160, 160)))):
            x = areas(**kw)
            print(f'{label}: {len(x)} areas; first {x[0]}; last {x[-1]}')
        return
    first, _, last = a.seeds.partition('-')
    versions = a.versions.split(',')
    jobs = [(c, int(n), s, versions, a.readings, a.count) for c in a.cases.split(',') for n in a.sizes.split(',') for s in range(int(first), int(last or first) + 1)]
    with multiprocessing.Pool(3) as pool:
        print(tables(pool.map(run, jobs, chunksize=1), versions))

if __name__ == '__main__':
    main()
