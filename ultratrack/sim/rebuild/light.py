#!/usr/bin/env python3
"""UltraTrack while live view changes its exposure, against the same scenes with the exposure locked (ultratrack/docs/study/brightness.md, "UltraTrack"). A closed loop as in nearer.py: pictures, readings and lens;
the exposure is metered from the picture as the lens shows it, blurred and a little magnified, and goes back into the pictures and the readings.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/light.py FILE FIRST LAST [CASE ...]         seeds FIRST to LAST - 1; JOBS processes; MODES=lock,1.5,4,8 WHO=ultra,single,fuji EVERY=3 (every third scene); results are added to FILE (json lines)
  nice work/venv/bin/python -I ultratrack/sim/rebuild/light.py show FILE [FILE ...]
  nice work/venv/bin/python -I ultratrack/sim/rebuild/light.py one CASE MODE SEED [WHO]           picture by picture

CASE: MOVE:LIGHT or MOVE:LIGHT:ms. MOVE: `swing` the subject stands, and the camera is turned so that it goes from side to side; `pan` the subject walks, and the camera follows it: the background goes by;
  `hold` nothing moves but the hand, 6 s, the subject at 3 m. The seed chooses 60, 120 or 240 deg/s at the most.
LIGHT: `asis`; `sun` 8 to 14 degrees to one side the background has 2.5 stops more or less, the subject keeps its own light; `window` something 5 stops brighter comes in at the edge;
  `shade` everything, also the subject, gets 2 stops more within 0.4 s, and back; `dim` as `window` with 2.5 times the noise and a base exposure of 1/60 s, up to 1/30.
  With `hold` the window stands across the edge of the picture.
MODE: `lock`, or the speed of the exposure in stops a second (ultratrack/scene/exposure.py), and what is taken out, e.g. 8-clip:
  -clip nothing is brighter than what the exposure of the lock shows, and the exposure only goes down   -noise as with the lock   -blur the exposure time as with the lock
  -before the tracker measures the light as before 2026-12-27   -all the picture is that of the lock, only its brightness is changed, by a factor for the whole picture as the tracker assumes it
Subjects: nearer.py's, and every fourth a plain spot of 14 to 24 pixels. Light is linear, with highlights up to 4 times white (ASSUMED: the photographs have no more than white).
ASSUMED: the picture grows with the lens as if the whole lens moved out (1 + extension / 35 mm).
"""
import json, multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..', 'scene')]
import nearer as nr
import anchor, bench, chase, exposure, photos, readings
from size_scenes import ease

W, H, FOCAL, DEGREE = nr.W, nr.H, nr.FOCAL, 17
START, LONG = 600, {'hold': 6600}
SPEEDS = 60, 120, 240
MOVES, LIGHTS = ('swing', 'pan'), ('asis', 'sun', 'window', 'shade', 'dim')
SHOT = 2.5e-4                               # noise: variance for a light of 1, 2 levels in the middle tones

_x = np.linspace(0, 1, 4097)
_levels = np.interp(np.arange(256) / 255, exposure.tone(_x), _x)
_t = np.clip((np.arange(256) - 235) / 20, 0, 1)
LINEAR = (_levels * (1 + 3 * _t * _t * (3 - 2 * _t))).astype(np.float32)            # of a photograph's level

YCC = np.array([[.299, .587, .114], [-.168736, -.331264, .5], [.5, -.418688, -.081312]], np.float32)

def linear(a):
    return np.interp(np.clip(a, 0, 255), np.arange(256), LINEAR).astype(np.float32)

def ycc(rgb):
    return np.clip(np.clip(rgb, 0, 255) @ YCC.T + (.5, 128.5, 128.5), 0, 255).astype(np.uint8)

def smeared(a, dx, dy):
    """Averaged over a movement of the content by (dx, dy) pixels."""
    n = min(int(np.hypot(dx, dy) / 2) + 1, 14)
    if n < 2:
        return a
    out, (h, w) = np.zeros_like(a), a.shape[:2]
    for k in (np.arange(n) + .5) / n - .5:
        out += a[np.clip(np.arange(h) - int(round(dy * k)), 0, h - 1)][:, np.clip(np.arange(w) - int(round(dx * k)), 0, w - 1)]
    return out / n

class Scene:
    def __init__(s, case, seed):
        s.move, s.light, *end = case.split(':')
        s.seed, rng = seed, np.random.default_rng((seed, 81))
        names = sorted(nr.PANORAMAS)
        def detail(name, w, h):
            u, v, _ = nr.PANORAMAS[name][rng.integers(len(nr.PANORAMAS[name]))]
            u, v = u + int(rng.integers(-w // 3, w // 3)), int(np.clip(v + rng.integers(-h // 6, h // 6), h // 2 + 1, 4095 - h // 2))
            return linear(np.asarray(photos.panorama(name)[v - h // 2:v + h // 2].take(np.arange(u - w // 2, u + w // 2) % 8192, 1), np.float32))
        one, two = rng.choice(len(names), 2, replace=False)
        s.kind, s.speed = ('photo', 'photo', 'box', 'spot')[seed % 4], SPEEDS[seed // 4 % 3]
        s.walks = bool(seed // 2 % 2) and s.move != 'hold'      # nearer: 4 m to 2.5 m
        w, h, wide = int(rng.integers(700, 1000)) & ~1, int(rng.integers(700, 1000)) & ~1, float(rng.uniform(.2, .45))
        if s.kind == 'spot':
            w = h = 64
            wide = float(rng.uniform(.045, .075))
            picture = np.full((64, 64, 3), linear(rng.uniform(15, 60) if rng.random() < .6 else rng.uniform(190, 230)), np.float32) * rng.uniform(.8, 1.2, 3).astype(np.float32)
        else:
            picture = detail(names[one], w, h)
        if s.kind == 'box':
            w, h, wide = 500, 1000, float(rng.uniform(.12, .2))
            picture = linear(rng.uniform(90, 200, 3).astype(np.float32)) + detail(names[one], w, h) * .1
            picture[90:-60, 50:-50] = linear(rng.uniform(15, 35)) + detail(names[one], 400, 850) * .03
            for y in range(int(rng.integers(150, 400)), 800, int(rng.integers(120, 260))):
                for x in range(120, 120 + 20 * int(rng.integers(5, 14)), 20):
                    picture[y:y + 26, x:x + int(rng.integers(5, 14))] = linear(200.)
        s.front, s.wide, s.high = nr.Plane(picture, wide), wide, wide * h / w
        s.behind = float(rng.uniform(1, 6))
        s.back = nr.Plane(detail(names[two], 3600, 1400), 3600 / FOCAL * (4 + s.behind))
        s.aim = (0., 0.) if s.kind == 'spot' else (float(rng.uniform(-.25, .25) * s.wide), float(rng.uniform(-.25, .25) * s.high))
        s.cam, s.roll = bench.with_tremor((seed, 'light').__repr__(), bench.tremble(rng, 1))
        s.zero, s.way, s.p = s.cam(0), 1 if rng.random() < .5 else -1, rng.uniform(0, 6, 3)
        s.stops = 2.5 if rng.random() < .5 else -2.5
        s.side_of_light = 1 if rng.random() < .5 else -1
        s.dim, s.end = s.light == 'dim', int(end[0]) if end else LONG.get(s.move, 3600)
        s.lamp = 18 if s.move == 'hold' else 26                 # degrees from the press to its middle

    def distance(s, t):
        return 4 - 1.5 * ease(t, START, 1800) if s.walks else 3.

    def turn(s, t):
        """The camera's turn: pixels to the right."""
        peak = s.speed * DEGREE / 1000                          # pixels a ms
        if s.move == 'swing':
            x, at, t0 = 0., 0., START
            for k in range(40):
                if t < t0:
                    break
                to = (170 if k % 2 == 0 else -170) * s.way
                ms = max(abs(to - at) * np.pi / 2 / peak, 60)
                x += (to - at) * ease(t, t0, ms)
                at, t0 = to, t0 + ms + 250
            return x
        if s.move == 'pan':
            a = min(700., peak * 2500 / (2 * np.pi))
            return s.way * a * np.sin(peak / a * max(t - START, 0)) * min(max(t - START, 0) / 200, 1)
        return 0.

    def offsets(s, t):
        """Of the background and of the subject from the picture's middle, pixels."""
        c = np.subtract(s.cam(t), s.zero)
        back = -s.turn(t) - c[0], -c[1]
        if s.move != 'pan':
            return back, back
        k = ease(t, START, 500)                                 # the photographer follows it as well as he can
        return back, (k * 45 * np.sin(t / 230 + s.p[0]) - c[0], k * 18 * np.sin(t / 310 + s.p[1]) - c[1])

    def turned(s, t, x, y, way=1):
        r = np.radians(s.roll(t)) * way
        return x * np.cos(r) - y * np.sin(r), x * np.sin(r) + y * np.cos(r)

    def zoom(s, lens):
        """How much larger the picture is than with the lens where the press found it."""
        out = lambda at: 1 + at * nr.UNIT / 1e5 / 35
        return out(lens) / out(nr.place_of(s.distance(0)))

    def where(s, t, lens):
        u, v = s.turned(t, *s.offsets(t)[1], -1)
        k = s.zoom(lens)
        return W / 2 + u * k, H / 2 + v * k

    def side(s, t):
        return min(s.wide, s.high) * FOCAL / s.distance(t)

    def on(s, t, x, y, margin=0.):
        (u, v), k, (a, b) = s.turned(t, x - W / 2, y - H / 2), s.distance(t) / FOCAL, s.offsets(t)[1]
        u, v = (u - a) * k + s.aim[0], (v - b) * k + s.aim[1]
        return bool(abs(u) < s.wide / 2 + margin * k and abs(v) < s.high / 2 + margin * k)

    def lit(s, x, y):
        """Of the background, (x, y) pixels from the press."""
        angle = x / DEGREE * s.side_of_light
        if s.light == 'sun':
            return exposure.light(angle, s.stops)[..., None].astype(np.float32)
        if s.light in ('window', 'dim'):
            return np.where((np.abs((angle - s.lamp + 30) % 60 - 30) < 5) & (np.abs(y) < 110), 32, 1)[..., None].astype(np.float32)
        return np.float32(1)

    def all_lit(s, t):
        return np.float32(2 ** (2 * (ease(t, 1000, 400) - ease(t, 2400, 400))) if s.light == 'shade' else 1)

    def picture(s, t, lens, shutter):
        """In linear light, and the place of what each pixel shows."""
        x, y = np.meshgrid(np.arange(W) - W / 2, np.arange(H) - H / 2)
        x, y = (v.astype(np.float32) for v in s.turned(t, x / s.zoom(lens), y / s.zoom(lens)))
        (bx, by), (fx, fy) = s.offsets(t)
        (b0, f0), (b1, f1) = s.offsets(t - shutter / 2), s.offsets(t + shutter / 2)
        blur = lambda d: abs(nr.place_of(d) - lens) * nr.UNIT / 1e5 / 2 * 27.1 / 4
        d, far = s.distance(t), 4 + s.behind
        back, _ = s.back.seen((x - bx) * far / FOCAL, (y - by) * far / FOCAL, far)
        back = smeared(nr.soft((back * s.lit(x - bx, y - by)).astype(np.float32), blur(far)), *np.subtract(b1, b0))
        places = np.full((H, W), nr.place_of(far), np.float32)
        r = int(np.hypot(s.wide, s.high) * FOCAL / d + 3 * blur(d) + np.hypot(*np.subtract(f1, f0))) + 8          # only the part of the picture around it
        u, v = (int(k) for k in s.where(t, lens))
        part = np.s_[min(max(v - r, 0), H - 8):max(min(v + r, H), 8), min(max(u - r, 0), W - 8):max(min(u + r, W), 8)]
        front, inside = s.front.seen((x[part] - fx) * d / FOCAL + s.aim[0], (y[part] - fy) * d / FOCAL + s.aim[1], d)
        a = np.concatenate([front * inside[..., None], inside[..., None]], 2).astype(np.float32)
        a = smeared(nr.soft(a, blur(d)), *np.subtract(f1, f0))
        back[part] = back[part] * (1 - a[..., 3:]) + a[..., :3]
        places[part] = np.where(inside > .5, nr.place_of(d), nr.place_of(far))
        return back * s.all_lit(t), places

class Exposure:
    """ultratrack/scene/exposure.py follow(), picture by picture."""
    def __init__(s, speed):
        s.speed, s.seen, s.ev, s.aim, s.due, s.time = speed, [], 0., 0., exposure.EVERY, 0.

    def at(s, t):
        if not s.speed:
            return 0.
        if t >= s.due and s.seen:
            s.due += exposure.EVERY * np.ceil((t - s.due + 1e-6) / exposure.EVERY)
            old = [m for u, m in s.seen if u <= t - exposure.DELAY] or [s.seen[0][1]]
            new = float(np.clip(s.seen[0][1] - old[-1], -exposure.MOST, exposure.MOST))
            if abs(new - s.ev) >= exposure.REST:
                s.aim = new
        s.ev += float(np.clip(s.aim - s.ev, -s.speed * (t - s.time) / 1000, s.speed * (t - s.time) / 1000))
        s.time = t
        return s.ev

class Told(anchor.Tracker):
    """With the reason why it is not sure."""
    def step(s, image, time):
        s.answer = super().step(image, time)
        return s.answer

    def why(s):
        r, t = s.answer, s.t
        if r.state == anchor.LOCKED:
            return ''
        if s.inside(s.px, s.py, 0) != (s.px, s.py):
            return 'outside'
        if s.gone >= 3:
            return 'left'
        if s.blob.r or s.tones.r:
            return 'blob' if s.blob.r else 'tones'
        if s.plain:
            return 'plain'
        if s.grain:
            return 'grain'
        if r.first > t.lock_first and r.recent > t.lock_recent:
            return 'both looks'
        return 'first look' if r.first > t.lock_first else 'recent look' if r.recent > t.lock_recent else 'rival'

    def at_truth(s, x, y):
        """What the looks cost at the right place with the light as it is estimated, and with the best factor on that: first, recent, the same, the factor."""
        light, kept, found = s.light, s.kept, []
        for k in (1, .5, .6, .7, .8, .9, 1.1, 1.25, 1.4, 1.7, 2):
            s.light, s.kept = int(light * k), {}
            a, b, *_ = s.both(int(x * 16), int(y * 16), 4)
            j, i = np.unravel_index((a + b).argmin(), a.shape)
            found.append((int(a[j, i]), int(b[j, i]), k))
        s.light, s.kept = light, kept
        return *found[0][:2], *min(found, key=lambda f: f[0] + f[1])

class Ultra(nr.Ultra):
    steady_light = True
    def frame(s, frame, t):
        if s.tracker is None:
            s.tracker = Told((W // 2, H // 2))
            s.tracker.steady_light = anchor.Look.clip = s.steady_light
        return super().frame(frame, t)

WHO = {**nr.WHO, 'ultra': Ultra}

def level(img, x, y, r=12):
    """Mean brightness around a place."""
    a = img[max(int(y) - r, 27):max(int(y) + r, 28), max(int(x) - r, 0):max(int(x) + r, 1), 0]
    return float(a.mean()) if a.size else np.nan

def run(a, tell=None):
    case, mode, seed, who = a
    s = Scene(case, seed)
    speed, *out = mode.split('-')
    meter = Exposure(0 if speed == 'lock' else float(speed))
    rng, base, longest, noise = np.random.default_rng((seed, 82)), (1000 / 60 if s.dim else 8.), (1000 / 30 if s.dim else 1000 / 60), SHOT * (6.25 if s.dim else 1)
    f, lens, rows, records, t = WHO[who](None), nr.Lens(nr.place_of(s.distance(0))), [], [], 0.
    f.steady_light = 'before' not in out
    last, seen, before, scan, first_level = -100, None, None, 0, None
    while t < s.end:
        at, ev = lens.now(t), meter.at(t)
        if 'clip' in out:
            ev = min(ev, 0.)
        time = base * 2 ** np.clip(ev, -4, np.log2(longest / base))         # the exposure time first, then the gain
        gain = 1. if 'noise' in out else 2. ** ev * base / time
        light, places = s.picture(t, at, base if 'blur' in out or 'all' in out else time)
        meter.seen.append((t, exposure.meter(light[60:-60])))
        if 'clip' in out:
            light = np.minimum(light, 1)
        x = light * np.float32(1 if 'all' in out else 2. ** ev)
        x = x + np.random.default_rng((seed, int(t * 1000))).normal(0, 1, x.shape).astype(np.float32) * np.sqrt(np.minimum(x, 1.5) * noise * gain + 1e-6)
        img = 255 * exposure.tone(x)
        if 'all' in out:
            img = img * 2 ** (min(ev, 0) / 2.2)             # only darker, so that nothing is cut off
        img = ycc(img)                                      # the tracker and the readings take brightness and colour: nearer.py and photos.py give them red, green and blue
        img[:chase.BAND] = img[H - chase.BAND:] = 0, 128, 128
        if before is not None and t - last >= nr.EVERY and t >= scan:
            last = t
            read = readings.Readings([before[0]], [before[1]], [before[2]], nr.MODEL, seed, before[3])._read(t)
            p, r, why, phase = f.record(t, read, seen, before[3])
            lens.go(t, r.output)
            own = (read[p][1] - nr.place_of(s.distance(before[0]))) / nr.DEPTH if read[p][0] < 2 else None
            records.append((round(t), own if own is None else round(own, 1), why, r.ok, phase, round(float(r.output) / nr.DEPTH, 2)))
            if not phase:
                scan = t + nr.SCAN
                lens.go(t + nr.SCAN - 100, nr.place_of(s.distance(t + nr.SCAN) if s.on(t, *nr.pc.point_xy(p)) else 4 + s.behind))
        fx, fy = s.where(t, at)
        x, y, sure, side = f.frame(chase.Frame(img, int(round(t)), fx, fy, s.side(t), True), t)
        seen, before = (x, y, sure), (t, img, places, at)
        rows.append(dict(t=round(t), dx=round(x - fx, 1), dy=round(y - fy, 1), sure=bool(sure), on=s.on(t, x, y, 4), err=round((at - nr.place_of(s.distance(t))) / nr.DEPTH, 2), ev=round(ev, 2), shutter=round(time, 1)))
        if who == 'ultra':
            now, tr = level(img, fx, fy), f.tracker
            first_level = first_level or max(now, 1.)
            rows[-1].update(light=round(tr.light / 4096, 3), true=round(now / first_level, 3), why=tr.why(), first=tr.answer.first, recent=tr.answer.recent)
            if tr.why() and not (tr.blob.r or tr.tones.r) and 0 < fx < W and 27 < fy < H - 27:
                rows[-1]['truth'] = tr.at_truth(fx, fy)
        if tell:
            tell(rows[-1], records[-1] if records and last == t else None, f)
        t += max(1000 / 60, time) * (1 + (rng.random() < (.75 if time < 17 else .2)))
    return dict(case=case, mode=mode, seed=seed, who=who, kind=s.kind, speed=s.speed, walks=s.walks, end=s.end, rows=rows, records=records)

def swings(at, least=1.):
    """How often the lens turns round after at least so many depths, and how far it goes then on the whole."""
    turns, way, low, high, up = 0, 0., at[0], at[0], 0
    for v in at:
        low, high = min(low, v), max(high, v)
        if up >= 0 and high - v >= least:
            turns, way, up, low = turns + (up > 0), way + (high - v), -1, v
        elif up <= 0 and v - low >= least:
            turns, way, up, high = turns + (up < 0), way + (v - low), 1, v
        elif up > 0:
            low = v
        elif up < 0:
            high = v
    return turns, float(np.abs(np.diff(at)).sum())

def marks(r):
    a = [x for x in r['rows'] if x['t'] >= START]
    t = np.array([x['t'] for x in a], float)
    ms = np.diff(np.append(t, r['end'])).clip(0, 80)
    sure, on, err = (np.array([x[k] for x in a]) for k in ('sure', 'on', 'err'))
    far = np.hypot([x['dx'] for x in a], [x['dy'] for x in a])
    share = lambda m: float((ms * m).sum() / ms.sum())
    lost = ~on & (far > 30)
    late = np.flatnonzero((t >= START + 1800) & (abs(err) > nr.RIGHT))
    ready = 0. if not len(late) else t[late[-1] + 1] - START - 1800 if late[-1] + 1 < len(t) else np.inf
    turns, way = swings(err)
    switch = t[1:][sure[1:] != sure[:-1]]
    near = lambda u: any(0 <= u - v <= 200 for v in switch)
    moved = [b[0] for b, c in zip(r['records'][1:], r['records']) if abs(b[5] - c[5]) >= .5 and b[0] >= START]
    off = abs(err) > nr.RIGHT
    return dict(white=share(~sure), spells=int((~sure[1:] & sure[:-1]).sum()), wrong=share(sure & lost), lost=share(lost), ends=bool(lost[-1]), late=float(np.median(abs(err))), off=share(off), off_green=share(off & sure), ready=ready,
                ev=float(np.ptp([x['ev'] for x in a])), turns=turns, way=way, moved=len(moved), after=sum(map(near, moved)), chance=share(np.array([near(u) for u in t])))

def show(files):
    seen = {}
    for f in files:
        for l in open(f):
            r = json.loads(l)
            seen[r['case'], r['mode'], r['who'], r['seed']] = r
    rows = list(seen.values())
    modes = sorted({(r['who'], r['mode']) for r in rows}, key=lambda m: (m[0] != 'ultra', m[0], m[1] != 'lock', m[1]))
    common = set.intersection(*({(r['case'], r['seed']) for r in rows if (r['who'], r['mode']) == m} for m in modes))
    rows = [r for r in rows if (r['case'], r['seed']) in common]
    for r in rows:
        r['m'], r['w'] = marks(r), (r['who'], r['mode'])
    print('| what | mode | runs | white | times white a run | lost | lost at the end | green on something else | off by > 3 depths | the same, green | not ready 1 s after the stop | exposure, stops | '
          'lens turns round, a run | its way, depths | moves; within 200 ms of a switch; by chance |\n' + '|---' * 15 + '|')
    groups = [('all', lambda r: True)] + [(c, lambda r, c=c: r['case'] == c) for c in dict.fromkeys(sorted(r['case'] for r in rows))] + [(k, lambda r, k=k: r['kind'] == k) for k in ('photo', 'box', 'spot')] + \
        [(f'{v} deg/s', lambda r, v=v: r['speed'] == v) for v in SPEEDS]
    for name, of in groups:
        for w in modes:
            x = [r['m'] for r in rows if of(r) and r['w'] == w]
            if x:
                g = lambda k: float(np.mean([v[k] for v in x]))
                print(f'| {name} | {" ".join(w)} | {len(x)} | {g("white"):.1%} | {g("spells"):.1f} | {g("lost"):.1%} | {sum(v["ends"] for v in x)} | {g("wrong"):.1%} | {g("off"):.1%} | {g("off_green"):.1%} | '
                      f'{sum(v["ready"] > 1000 for v in x)} | {g("ev"):.2f} | {g("turns"):.1f} | {g("way"):.0f} | {g("moved"):.0f}; {sum(v["after"] for v in x) / max(sum(v["moved"] for v in x), 1):.0%}; {g("chance"):.0%} |')
    print('\nwhy white, ms a run (times it began, all runs):')
    for w in modes:
        count, begins, n = {}, {}, sum(r['w'] == w for r in rows)
        for r in rows:
            if r['w'] == w and w[0] == 'ultra':
                for a, b in zip([dict(why='')] + r['rows'], r['rows']):
                    if b['why']:
                        count[b['why']] = count.get(b['why'], 0) + 1
                        begins[b['why']] = begins.get(b['why'], 0) + (not a['why'])
        print(f'{w[1]:10}', ', '.join(f'{k} {v / n * 29:.0f} ({begins[k]})' for k, v in sorted(count.items(), key=lambda i: -i[1])))
    print('\nwhite pictures: the looks at the right place would pass (first <= 200, recent <= 150) with the light as estimated / with the best factor on it; medians')
    for w in modes:
        x = np.array([b['truth'] for r in rows if r['w'] == w for b in r['rows'] if 'truth' in b])
        if len(x):
            print(f'{w[1]:10} {len(x)}: {np.mean((x[:, 0] <= 200) & (x[:, 1] <= 150)):.0%} / {np.mean((x[:, 2] <= 200) & (x[:, 3] <= 150)):.0%}; first {np.median(x[:, 0]):.0f} -> {np.median(x[:, 2]):.0f}, recent {np.median(x[:, 1]):.0f} -> {np.median(x[:, 3]):.0f}')
    print('\nestimate of the light against the brightness at the subject, on it: |log2|, median / 90 %; the same in the last second')
    for w in modes:
        if w[0] == 'ultra':
            print(f'{w[1]:10}', '; '.join(f'{np.median(x):.2f} / {np.quantile(x, .9):.2f}' for last in (99999, 1000) for x in [np.array([abs(np.log2(max(b['light'], .05) / max(b['true'], .05)))
                  for r in rows if r['w'] == w for b in r['rows'] if b['on'] and b['t'] > r['end'] - last])] if len(x)))

def main():
    a = sys.argv[1:]
    if a[0] == 'show':
        return show(a[1:])
    if a[0] == 'one':
        def tell(row, record, f):
            print(*(f'{k}={v}' for k, v in row.items()), '|', *(record or ()))
        return print(marks(run((a[1], a[2], int(a[3]), (a + ['ultra'])[4]), tell)))
    cases = a[3:] or [f'{m}:{l}' for m in MOVES for l in LIGHTS]
    every = int(os.environ.get('EVERY', 1))                 # of the scenes, spread evenly
    jobs = [(c, m, n, w) for n in range(int(a[1]), int(a[2])) for i, c in enumerate(cases) if (i + n) % every == 0 for m in os.environ.get('MODES', 'lock,1.5,4,8').split(',') for w in os.environ.get('WHO', 'ultra').split(',')]
    if os.path.exists(a[0]):                                # what is there already is not done again
        done = {tuple(json.loads(l)[k] for k in ('case', 'mode', 'seed', 'who')) for l in open(a[0])}
        jobs = [j for j in jobs if j not in done]
    with multiprocessing.Pool(int(os.environ.get('JOBS', 4))) as pool, open(a[0], 'a') as out:
        for r in pool.imap_unordered(run, jobs, 1):
            print(json.dumps(r, default=float), file=out, flush=True)

if __name__ == '__main__':
    main()
