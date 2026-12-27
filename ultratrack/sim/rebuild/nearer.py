#!/usr/bin/env python3
"""Going nearer fast: the camera goes from one distance to another, in a closed loop. The lens goes where the focus says, the pictures are blurred by where it is,
and the readings come from these pictures.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/nearer.py FILE FIRST LAST [CASE ... | away]        seeds FIRST to LAST - 1; JOBS processes; results are added to FILE (json lines)
  nice work/venv/bin/python -I ultratrack/sim/rebuild/nearer.py show FILE [FILE ...]
  nice work/venv/bin/python -I ultratrack/sim/rebuild/nearer.py white FILE [FILE ...]             how long the square is white though it is right, and green though it isn't
  nice work/venv/bin/python -I ultratrack/sim/rebuild/nearer.py one WHO CASE SEED                 record by record

CASE: FROM:TO:MS in metres, e.g. 3:.4:2000; WHO=ultra,fuji,single of the environment; also away (.4:3:2000), still (1:1:1000), there and back
(3:.4:3:1000: a second each way and PAUSE between), and :cross behind it, something goes by; :wall behind it, what is behind the subject is 4 to 20 cm away. HOLD: ms after the last way.
The subject is flat: a photograph's detail of 700 to 1000 pixels on 15 to 45 cm, so that detail appears when near; every third one is a narrow box with a plain dark panel. Behind it another photograph.
The hand shakes and walks. The lens as a 35 mm f/2 has it, 5 units in a depth of field; a picture every 16.7 ms of which 45 % are left out.
ASSUMED: the lens goes 600 depths of field a second (SPEED) after 20 ms; a record every 33 ms, from the picture before; phase detection as far as ultratrack/sim/readings.py can shift, 60 depths (SHIFTS=17: 170).
"""
import json, multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scene')]
import point_choice as pc
DEPTH, UNIT = 5, 344                        # the lens: units in a depth of field, 1/100 um in one
pc.DEPTH, pc.UNIT, pc.LENS = DEPTH, UNIT, 35 * 35 * 10000 // UNIT
import anchor, bench, chase, guard, guard_bench, photos, readings, scene3d, shown
from size_scenes import ease

readings.PER_UNIT = .424 * UNIT / 100 / 2 / (1000 * readings.SENSOR / 640)
readings.SHIFTS = int(os.environ.get('SHIFTS', 6))
SPEED = float(os.environ.get('SPEED', 600)) * DEPTH / 1000          # units a ms
MODEL = os.environ.get('MODEL', 'likely')
W, H, FOCAL, START, HOLD, EVERY = 640, 480, photos.FOCAL, 1200, int(os.environ.get('HOLD', 2000)), 28
SCAN = 2000                                 # ms of a contrast scan; the lens is there before the first picture after it
RIGHT = 3                                   # depths of field
PAUSE = 500                                 # ms, before it goes back
PANORAMAS = {**photos.FIRST, **photos.SECOND, **photos.THIRD}

def place_of(metres):
    return pc.LENS / (100 * metres)         # thin lens, far from its focal length

def smaller(a):
    a = a[:a.shape[0] & ~1, :a.shape[1] & ~1]
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4

def soft(a, sigma):
    """Blurred; large blurs on a smaller picture."""
    if sigma < .3:
        return a
    if sigma > 3 and min(a.shape[:2]) > 64:
        b = soft(smaller(a), np.sqrt(max(sigma * sigma - .5, 0)) / 2)
        y, x = np.clip((np.arange(a.shape[0]) - .5) / 2, 0, b.shape[0] - 1.001), np.clip((np.arange(a.shape[1]) - .5) / 2, 0, b.shape[1] - 1.001)
        j, i = y.astype(int), x.astype(int)
        v, u = (y - j)[:, None, None].astype(np.float32), (x - i)[None, :, None].astype(np.float32)
        b = b[j] * (1 - v) + b[j + 1] * v
        return b[:, i] * (1 - u) + b[:, i + 1] * u
    r = int(3 * sigma) + 1
    k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma)).astype(np.float32)
    k /= k.sum()
    for axis in 0, 1:
        b = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(3)], 'edge')
        n = a.shape[axis]
        a = sum(w * (b[i:i + n] if axis == 0 else b[:, i:i + n]) for i, w in enumerate(k))
    return a

class Plane:
    """A picture on a plane, `wide` metres wide."""
    def __init__(s, picture, wide):
        s.levels, s.per = [np.asarray(picture, np.float32)], picture.shape[1] / wide
        while min(s.levels[-1].shape[:2]) > 8:
            s.levels.append(smaller(s.levels[-1]))

    def seen(s, x, y, d):
        """x, y: metres from its middle on the plane at distance d -> colours, inside."""
        k = int(np.clip(np.floor(np.log2(max(s.per * d / FOCAL, 1)) + .3), 0, len(s.levels) - 1))
        a = s.levels[k]
        per = s.per / 2 ** k
        u, v = x * per + a.shape[1] / 2 - .5, y * per + a.shape[0] / 2 - .5
        inside = np.clip(np.minimum(a.shape[1] / 2 - abs(u - a.shape[1] / 2 + .5), a.shape[0] / 2 - abs(v - a.shape[0] / 2 + .5)) * FOCAL / d / per + .5, 0, 1)
        u, v = np.clip(u, 0, a.shape[1] - 1.001), np.clip(v, 0, a.shape[0] - 1.001)
        i, j = u.astype(np.int32), v.astype(np.int32)
        e, f = (u - i)[..., None], (v - j)[..., None]
        n, flat = a.shape[1], a.reshape(-1, 3)
        i = j * n + i
        return (flat[i] * (1 - e) + flat[i + 1] * e) * (1 - f) + (flat[i + n] * (1 - e) + flat[i + n + 1] * e) * f, inside

def parts(case):
    """The distances, then the ms from one to the next; and what else."""
    p = case.split(':')
    more = p[-1:] if p[-1].isalpha() else []
    return [float(v) for v in p[:len(p) - len(more)]], more

def lasts(case):
    *places, ms = parts(case)[0]
    return (len(places) - 1) * (ms + PAUSE) - PAUSE

class Scene:
    def __init__(s, case, seed):
        (*s.way_points, s.leg), more = parts(case)
        s.a, s.b, s.ms, s.seed = s.way_points[0], s.way_points[-1], lasts(case), seed
        rng = np.random.default_rng((seed, 71))
        names = sorted(PANORAMAS)
        def detail(name, w, h):
            u, v, _ = PANORAMAS[name][rng.integers(len(PANORAMAS[name]))]
            p = photos.panorama(name)
            u, v = u + int(rng.integers(-w // 3, w // 3)), int(np.clip(v + rng.integers(-h // 6, h // 6), h // 2 + 1, 4095 - h // 2))
            return np.asarray(p[v - h // 2:v + h // 2].take(np.arange(u - w // 2, u + w // 2) % 8192, 1), np.float32)
        one, two = rng.choice(len(names), 2, replace=False)
        s.box = seed % 3 == 2
        w, h = int(rng.integers(700, 1000)) & ~1, int(rng.integers(700, 1000)) & ~1
        wide = float(rng.uniform(.15, .45))
        picture = detail(names[one], w, h)
        if s.box:                           # a plain dark panel with a bright edge and a little print
            w, h, wide = 500, 1000, float(rng.uniform(.09, .16))
            picture = detail(names[one], w, h) * .25 + rng.uniform(90, 200, 3).astype(np.float32) * .75
            picture[90:-60, 50:-50] = rng.uniform(15, 35) + detail(names[one], 400, 850) * .06
            for y in range(int(rng.integers(150, 400)), 800, int(rng.integers(120, 260))):
                n = int(rng.integers(5, 14))
                for x in range(120, 120 + 20 * n, 20):
                    picture[y:y + 26, x:x + int(rng.integers(5, 14))] = 200
        s.front, s.wide, s.high = Plane(picture, wide), wide, wide * h / w
        s.behind = float(rng.uniform(.8, 4))                                                # m behind it
        if 'wall' in more:
            s.behind *= .05                 # it hangs on a wall, which goes with it: the place stays on it also if it isn't recognised
        s.back = Plane(detail(names[two], 2400, 1400), 2.6 * (max(s.way_points) + s.behind))
        s.cross = Plane(detail(names[two], 700, 1000), .3) if 'cross' in more else None      # :cross: something 30 cm wide goes by, half as far away, 1 m a second
        s.way = 1 if rng.random() < .5 else -1
        s.aim = float(rng.uniform(-.25, .25) * s.wide), float(rng.uniform(-.25, .25) * s.high)      # what is pressed on, from its middle
        s.cam, s.roll = bench.with_tremor((seed, 'nearer').__repr__(), bench.tremble(rng, 1))
        p, q = rng.uniform(0, 6, 3), rng.uniform(.6, 1.3, 2)
        moves = lambda t: ease(t, START - 100, 300) * (1 - ease(t, START + s.ms - 100, 400)) if s.ms and len(set(s.way_points)) > 1 else 0.
        s.sway = lambda t: (.012 * q[0] * np.sin(2 * np.pi * .95 * t / 1000 + p[0]) * moves(t) + .002 * np.sin(t / 500 + p[2]), .010 * q[1] * np.sin(2 * np.pi * 1.9 * t / 1000 + p[1]) * moves(t))
        s.end = START + s.ms + HOLD
        s.zero = s.cam(0), s.sway(0)

    def distance(s, t):
        return s.a + sum((b - a) * ease(t, START + k * (s.leg + PAUSE), s.leg) for k, (a, b) in enumerate(zip(s.way_points, s.way_points[1:])))

    def off(s, t):
        """Of the picture's middle from the pressed place: pixels by turning, metres by moving. The photographer keeps the subject about in the middle, with half of the sway left."""
        c, w = np.subtract(s.cam(t), s.zero[0]), np.subtract(s.sway(t), s.zero[1])
        return c, w * .5

    def where(s, t, x=0., y=0.):
        """In the picture: a place on the subject, metres from the pressed one."""
        c, w = s.off(t)
        r, k = np.radians(s.roll(t)), FOCAL / s.distance(t)
        u, v = (x - w[0]) * k - c[0], (y - w[1]) * k - c[1]
        return W / 2 + u * np.cos(r) + v * np.sin(r), H / 2 - u * np.sin(r) + v * np.cos(r)

    def side(s, t):
        """Pixels: its smaller side."""
        return min(s.wide, s.high) * FOCAL / s.distance(t)

    def on(s, t, x, y, margin=0.):
        """Is that place of the picture on it?"""
        c, w = s.off(t)
        r, k = np.radians(s.roll(t)), FOCAL / s.distance(t)
        x, y = x - W / 2, y - H / 2
        u, v = x * np.cos(r) - y * np.sin(r), x * np.sin(r) + y * np.cos(r)
        u, v = (u + c[0]) / k + w[0] + s.aim[0], (v + c[1]) / k + w[1] + s.aim[1]
        return abs(u) < s.wide / 2 + margin / k and abs(v) < s.high / 2 + margin / k

    def picture(s, t, lens):
        """The frame with the lens there, and the place of what each pixel shows."""
        (cx, cy), w = s.off(t)
        r, d = np.radians(s.roll(t)), s.distance(t)
        x, y = np.meshgrid(np.arange(W, dtype=np.float32) - W / 2, np.arange(H, dtype=np.float32) - H / 2)
        x, y = x * np.cos(r) - y * np.sin(r) + cx, x * np.sin(r) + y * np.cos(r) + cy
        blur = lambda d: abs(place_of(d) - lens) * UNIT / 1e5 / 2 * 27.1 / 4               # a disc of so many pixels, as a bell of a quarter
        far = d + s.behind
        back, _ = s.back.seen(x * far / FOCAL + w[0], y * far / FOCAL + w[1], far)
        back = soft(back, blur(far))
        front, inside = s.front.seen(x * d / FOCAL + w[0] + s.aim[0], y * d / FOCAL + w[1] + s.aim[1], d)
        a = soft(np.concatenate([front * inside[..., None], inside[..., None]], 2).astype(np.float32), blur(d))
        img = back * (1 - a[..., 3:]) + a[..., :3]
        places = np.where(inside > .5, place_of(d), place_of(far)).astype(np.float32)
        if s.cross:
            n = d / 2
            c, inside = s.cross.seen(x * n / FOCAL - s.way * (t - START - 700) / 1000, y * n / FOCAL, n)
            a = soft(np.concatenate([c * inside[..., None], inside[..., None]], 2).astype(np.float32), blur(n))
            img = img * (1 - a[..., 3:]) + a[..., :3]
            places = np.where(inside > .5, place_of(n), places).astype(np.float32)
        img = img + np.random.default_rng((s.seed, int(t * 1000))).normal(0, 2, img.shape)
        out = scene3d.ycc(np.clip(img, 0, 255).astype(np.float32))
        out[:chase.BAND] = out[H - chase.BAND:] = 0, 128, 128
        return out, places

class Lens:
    def __init__(s, at):
        s.at = s.to = s.next = at
        s.time = s.since = 0.

    def go(s, time, to):
        s.now(time)
        s.since, s.next = time + 20, float(np.clip(to, 0, place_of(.33)))

    def now(s, time):
        while s.time < time:
            if s.time >= s.since:
                s.to = s.next
            step = min(time - s.time, 5.)
            s.at += float(np.clip(s.to - s.at, -SPEED * step, SPEED * step))
            s.time += step
        return s.at

class Watched(guard.Wait):
    """With what it says about the follower's own point."""
    why = ''
    def allowed(s, choice, time, window, points, follower):
        own = points[follower][1] if follower in points and points[follower][0] < 2 else None
        out = super().allowed(choice, time, window, points, follower)
        near = [p for p in window if max(abs(p[0] - follower[0]), abs(p[1] - follower[1])) <= 1]
        s.why = 'lost' if s.lost else 'nothing read' if not near else 'own used' if follower in out else 'own refused' if own is not None else 'beside used' if out else 'beside refused'
        return out

class Ultra:
    WAIT = Watched
    def __init__(s, first):
        s.tracker = None
        s.wait = s.WAIT()
        s.choice = pc.Choice(prevention=s.wait, depth=DEPTH)

    def frame(s, frame, t):
        if s.tracker is None:
            s.tracker = anchor.Tracker((W // 2, H // 2))
            s.tracker.grows = 'NOT_GROWN' not in os.environ
        r = s.tracker.step(frame.image, frame.time)
        s.size = s.told if t else 4096                  # the record has the result of the frame before
        s.told = s.tracker.size.total if s.tracker.first else 4096
        return r.x, r.y, r.state == anchor.LOCKED, r.drawn.side

    def record(s, t, points, seen, lens):
        x, y, sure = seen[:3]
        p = int(np.clip((10 * x - 288 + 448 * 100) // 448 - 100, 0, 12)), int(np.clip((10 * y - 832 + 448 * 100) // 448 - 100, 0, 6))
        s.wait.sure_of_it = sure
        if p in points and points[p][0] < 2:
            s.tracker.read = s.tracker.read[0] + 1, int(points[p][1])
        s.tracker.lens = int(lens)
        s.wait.size = s.size if 'NO_SIZE' not in os.environ else 4096
        r = s.choice.step(int(t) + 1000, points, p, lens=int(lens))
        return p, r, s.wait.why, s.choice.uses_phase

class Single:
    """Phase detection of the middle point alone."""
    def __init__(s, first):
        s.choice = pc.Choice(depth=DEPTH)

    def frame(s, frame, t):
        return W / 2, H / 2, True, 30

    def record(s, t, points, seen, lens):
        p = 6, 3
        r = s.choice.step(int(t) + 1000, {q: v if q == p else (2, 0) for q, v in points.items()}, p, lens=int(lens))
        return p, r, '', s.choice.uses_phase

class Fuji:
    """The camera's own follower and choice, untouched."""
    def __init__(s, first):
        s.loop = guard_bench.Loop('stock', (6, 3))
        s.loop.choice = pc.Choice(depth=DEPTH)
    

    def frame(s, frame, t):
        r = s.loop.camera.live_frame(frame)
        x0, y0, x1, y1 = s.loop.camera.rect() if hasattr(s.loop.camera, 'rect') else (0, 0, 0, 0)
        s.lost = bool(r.lost)
        return r.x, r.y, not s.lost, 33

    def record(s, t, points, seen, lens):
        p = s.loop.camera.focus_point
        r = s.loop.choice.step(int(t) + 1000, points, p, lost=not seen[2], lens=int(lens))
        s.loop.point = r.point
        return p, r, '', s.loop.choice.uses_phase

WHO = {'ultra': Ultra, 'fuji': Fuji, 'single': Single}

def run(a, tell=None):
    who, case, seed = a
    s = Scene(case, seed)
    rng = np.random.default_rng((seed, 72))
    times, t = [], 0.
    while t < s.end:
        times.append(t)
        t += 1000 / 60 * (1 + (rng.random() < .75))         # 43 % left out
    f, lens, rows, records = WHO[who](None), Lens(place_of(s.a)), [], []
    last, seen, before, scan = -100, None, None, 0
    for t in times:
        at = lens.now(t)
        img, places = s.picture(t, at)
        if before is not None and t - last >= EVERY and t >= scan:
            last = t
            read = readings.Readings([before[0]], [before[1]], [before[2]], MODEL, seed, before[3])._read(t)
            p, r, why, phase = f.record(t, read, seen, before[3])
            lens.go(t, r.output)
            true = place_of(s.distance(before[0]))
            own = (read[p][1] - true) / DEPTH if read[p][0] < 2 else None
            records.append((round(t), own if own is None else round(own, 1), why, r.ok, r.state, round((r.output - place_of(s.distance(t))) / DEPTH, 1), phase, s.on(before[0], *pc.point_xy(p))))
            if not phase:
                scan = t + SCAN
                lens.go(t + SCAN - 400, place_of(s.distance(t + SCAN) if s.on(t, *pc.point_xy(p)) else s.distance(t + SCAN) + s.behind))
        fx, fy = s.where(t)
        x, y, sure, side = f.frame(chase.Frame(img, int(round(t)), fx, fy, s.side(t), True), t)
        seen, before = (x, y, sure), (t, img, places, at)
        rows.append((round(t), round(x - fx, 1), round(y - fy, 1), bool(sure), bool(s.on(t, x, y)), round((at - place_of(s.distance(t))) / DEPTH, 2), side, round(s.side(t), 1), round(getattr(f, 'told', 4096) / 4096, 3)))
        if tell:
            tell(rows[-1], records[-1] if records and last == t else None, f)
    return dict(who=who, case=case, seed=seed, box=s.box, side=round(s.side(0)), rows=rows, records=records)

def marks(r):
    """In numbers: see the head of the table."""
    a = np.array([[float(v) for v in x] for x in r['rows']])
    start, stop = START, START + lasts(r['case'])
    t, on, sure, err = a[:, 0], a[:, 4] > 0, a[:, 3] > 0, abs(a[:, 5])
    way, after = (t >= start) & (t < stop), t >= stop
    wrong = np.flatnonzero(after & (err > RIGHT))
    ready = 0 if not len(wrong) else t[wrong[-1] + 1] - stop if wrong[-1] + 1 < len(t) else np.inf
    left = np.flatnonzero(~on)
    white = np.flatnonzero(~sure & (t > start))
    grown = a[:, 6] / np.maximum(a[0, 6] * a[:, 7] / a[0, 7], min(shown.SMALLEST, a[0, 6]))         # the square has a least size
    return dict(on=on[after].mean(), end=float(on[-1]), left=t[left[0]] - start if len(left) else np.inf, green=sure[way].mean(), green_end=sure[t > t[-1] - 1000].mean(), white=t[white[0]] - start if len(white) else np.inf,
                late=np.median(err[way]), worst=err[way].max(), sharp=(err[way] <= RIGHT).mean(), ready=ready, error_end=np.median(err[t > t[-1] - 500]), scans=sum(not x[6] for x in r['records']),
                shift=float(np.hypot(*a[-1, 1:3]) / a[-1, 7]), size=float(np.median(grown[t > t[-1] - 500])), size_way=float(np.median(grown[way])),
                known=float(np.median((a[:, 8] / (a[:, 7] / a[0, 7]))[t > t[-1] - 500])) if a.shape[1] > 8 else 1.)      # the tracker's size, against the true one

def show(files):
    rows = [json.loads(l) for f in files for l in open(f)]
    print('| case | who | runs | on it after / at the end | green on the way / last s | sharp on the way | late, median / most, depths | ready within 0.3 s / 1 s / ever | ready, median ms | scans | square / true size, way / end |\n' + '|---' * 11 + '|')
    for case in dict.fromkeys(r['case'] for r in rows):
        for who in dict.fromkeys(r['who'] for r in rows):
            m = [marks(r) for r in rows if r['case'] == case and r['who'] == who]
            if not m:
                continue
            g = lambda k, f=np.mean: float(f([x[k] for x in m]))
            q = np.array([x['ready'] for x in m])
            print(f'| {case} | {who} | {len(m)} | {g("on"):.0%} / {g("end", sum):.0f} | {g("green"):.0%} / {g("green_end"):.0%} | {g("sharp"):.0%} | {g("late", np.median):.1f} / {g("worst", np.median):.0f} | '
                  f'{(q <= 300).sum()} / {(q <= 1000).sum()} / {np.isfinite(q).sum()} | {np.median(q):.0f} | {g("scans", sum):.0f} | {g("size_way", np.median):.2f} / {g("size", np.median):.2f} |')

def white(r):
    """From the first movement on, ms: the longest stay white (only green ends it) counted while it is on the subject and in focus; green beside the subject; and whether it ends white though right."""
    rows = r['rows']
    longest = stay = beside = 0
    for x, after in zip(rows, rows[1:]):
        if x[0] <= START:
            continue
        ms, right = after[0] - x[0], x[4] and abs(x[5]) <= RIGHT
        stay = 0 if x[3] else stay + ms * right
        longest, beside = max(longest, stay), beside + ms * bool(x[3] and not x[4])
    return longest, beside, bool(not x[3] and right)

def show_white(files):
    for f in files:
        rows = [json.loads(l) for l in open(f)]
        for key in dict.fromkeys((r['case'], r['who']) for r in rows):
            m = [(*white(r), r['seed']) for r in rows if (r['case'], r['who']) == key]
            print(f, *key, len(m), 'runs; white over 1 s though right: seeds', [v[3] for v in m if v[0] > 1000], '; white though right at the end:', [v[3] for v in m if v[2]], '; green beside it over 0.2 s:', [v[3] for v in m if v[1] > 200])

CASES = '3:.4:1000', '3:.4:2000', '3:.4:3000', '3:1:1000', '1:.4:1000'
AWAY = '.4:3:1000', '.4:3:2000', '.4:1:1000', '1:3:1000', '3:.4:3:1000'

def main():
    a = sys.argv[1:]
    if a[0] == 'show':
        return show(a[1:])
    if a[0] == 'white':
        return show_white(a[1:])
    if a[0] == 'one':
        def tell(row, record, f):
            print(*row, '|', *(record or ()))
        return print({k: v if not isinstance(v, float) else round(v, 2) for k, v in marks(run((a[1], a[2], int(a[3])), tell)).items()})
    jobs = [(w, c, n) for n in range(int(a[1]), int(a[2])) for c in (AWAY if a[3:] == ['away'] else a[3:] or CASES) for w in os.environ.get('WHO', 'ultra,fuji,single').split(',')]
    with multiprocessing.Pool(int(os.environ.get('JOBS', 6))) as pool, open(a[0], 'a') as out:
        for r in pool.imap_unordered(run, jobs, 1):
            print(json.dumps(r, default=float), file=out, flush=True)

if __name__ == '__main__':
    main()
