#!/usr/bin/env python3
"""The combined prototype (ultratrack/sim/guard.py) against stock, part by part, with the original follower and point choice in one loop.

  nice work/venv/bin/python -I ultratrack/sim/guard_bench.py turns|scenes|points|press [--first 300] [--seeds 20] [--save FILE] ...

Every version sees the same frames and the same distance readings. The marks are those of ultratrack/sim/score.py, measured from the spot
the follower was started on. Focus: the last chosen point that had a reading; it is right within RIGHT depths of field of the
spot's true distance. Everything is in the camera's own units (point_choice.py: 0.43 um at the sensor, DEPTH = 40 of them at f/2)
and in 16:9. "scan" cases: the press starts out of focus, the firmware focuses and then sends 0x1658.
The camera moves as a hand holds it (ultratrack/scene/hand.py): tremor, uneven turn, overshoot and correction; --smooth is a control.
MODELLED: what the AF measures. --readings easy|likely|hard: ultratrack/sim/readings.py, worked out from the picture and its depth.
"dots": the old model, one random pixel of each point's area, 20 % of the points failing at random; still used by `points` and `press`.
One measurement per 33 ms. Every drawn case has its own background, subject and hand (ultratrack/sim/seeds.py; --old-seeds: one per seed). Tuned on seeds below 1000; report others.
"""
import argparse, collections, copy, dataclasses, json, os, sys, time
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'rebuild'), os.path.join(HERE, '..', 'scene')]
import guard, hand, readings as rd, scene3d, score, seeds, session
import point_choice as pc

VERSIONS = {'stock': (), 'look': ('look',), 'distance': ('distance',), 'wait': ('wait',), 'restart': ('restart',),
            'movement': ('movement',), 'all': guard.ALL, 'all+move': guard.MOVE}
NEW = 'near', 'take', 'unseen', 'speed', 'centre', 'peak'                 # rules from the from-scratch design, each on top of the ones before
VERSIONS.update({p: guard.MOVE + NEW[:k + 1] for k, p in enumerate(NEW)})
VERSIONS['new'] = guard.PARTS
VERSIONS.update({f'-{p}': tuple(q for q in guard.PARTS if q != p) for p in guard.PARTS})
DEPTH, NEAR = pc.DEPTH, 2000
BACK, BEHIND, FRONT = NEAR - 15 * DEPTH, NEAR - 5 * DEPTH, NEAR + 20 * DEPTH   # background, lookalike, something in front
RIGHT = 3                                       # one depth of field each way at f/2.8 for the usual circle of 0.018 mm (picture diagonal / 1500)
PICTURE = '16:9'
EVERY = 33                                      # ms between measurements

# --- distances -------------------------------------------------------------------------------------

class Readings:
    """What the AF would measure: {point: (quality, position)} for all points at time t. surfaces(t): [(x, y, width, height,
    position)] in 640x480 pixels, nearest first; the rest is `back`. A point sees one of the surfaces in its area, by share."""
    GRID = (np.arange(5) - 2) / 5 * session.PITCH

    def __init__(s, surfaces, seed, invalid=.2, noise=.5, back=BACK):
        s.surfaces, s.seed, s.invalid, s.noise, s.back = surfaces, seed, invalid, noise, back

    def __call__(s, t):
        rng = np.random.default_rng((s.seed, 11, int(t * 10)))
        pick, bad, noise = rng.integers(0, 25, len(pc.POINTS)), rng.random(len(pc.POINTS)) < s.invalid, rng.normal(0, s.noise * DEPTH, len(pc.POINTS))
        seen, out = s.surfaces(t), {}
        for p, k, b, n in zip(pc.POINTS, pick, bad, noise):
            x, y = np.add(session.point_xy(p), (s.GRID[k % 5], s.GRID[k // 5]))
            d = next((d for cx, cy, w, h, d in seen if abs(x - cx) < w / 2 and abs(y - cy) < h / 2), s.back)
            out[p] = (2, 0) if b else (0, int(d + n))
        return out

def world_surfaces(w, near=lambda t: NEAR):
    """The surfaces of a ultratrack/sim/rebuild/worlds.py World; near(t): the subject's distance."""
    def f(t):
        c, out = w.camera(t), []
        (x, y), size = w.where(t), w.size * w.grow(t)
        if w.front and w.front(t):
            a, b = w.front(t)
            out.append((a - c[0], b - c[1], 1.4 * w.size, 1.4 * w.size, FRONT))
        if w.cover and w.cover(t):
            out.append((x, y, 1.4 * w.size, 1.4 * w.size, FRONT))
        out.append((x, y, size, size, near(t)))
        if w.lookalike:
            a, b = w.lookalike(t)
            out.append((a - c[0], b - c[1], w.size, w.size, BEHIND))
        return out
    return f

class DepthReadings:
    """The same from rendered depth maps (metres), in the camera's unit (point_choice.py): 0.43 um at the sensor."""
    def __init__(s, times, depth, seed, focal=35, invalid=.2, noise=.5):
        s.focal, s.depth, s.seed, s.invalid, s.noise = focal, dict(zip(times, depth)), seed, invalid, noise

    def position(s, metres):
        return min(s.focal ** 2 / metres * 100 / pc.UNIT, 32767)            # mm^2 / m = um; a position has 16 bits

    def __call__(s, t):
        rng, out = np.random.default_rng((s.seed, 12, int(t * 10))), {}
        for p in pc.POINTS:
            (x, y), i, j = session.point_xy(p), *rng.integers(-20, 21, 2)
            d, bad, n = s.depth[t][min(int(y + i), 479), min(int(x + j), 639)], rng.random() < s.invalid, rng.normal(0, s.noise * DEPTH)
            out[p] = (2, 0) if bad or np.isnan(d) else (0, int(s.position(d) + n))
        return out

MODEL = 'likely'                                # --readings

def modelled(times, pictures, positions, seed, lens, path):
    """ultratrack/sim/readings.py on a run; path(t): where the picture's movement can be read from, pixels."""
    span = 5.
    return rd.Readings(times, pictures, positions, MODEL, seed, lens, lambda t: np.subtract(path(t + span), path(t - span)) / (2 * span))

# --- the loop --------------------------------------------------------------------------------------

@dataclasses.dataclass
class Record:
    frame: object
    result: object
    chosen: tuple           # None: no measurement on this frame; else (point, position or None)

class Loop:
    """Original follower, frame task and point choice, closed as in the camera: the chosen point is reported to the frame task."""
    def __init__(s, version, point, picture=PICTURE, cfg=None, focal=pc.FOCAL):
        s.parts = VERSIONS[version] if isinstance(version, str) else version
        s.camera = guard.camera(point, s.parts, restart_point=s._report, picture=picture, cfg_overrides=cfg)
        s.point, s.measured, s.points, s.user, s.scanned, s.focal = point, None, None, point, False, focal
        s._choice()

    def _choice(s):
        s.wait = guard.Wait() if 'wait' in s.parts else None
        s.choice = pc.Choice(prevention=s.wait, focal=s.focal)

    def press(s, point):
        """The button is pressed again: a new request, so the choice has no history either."""
        s.point = s.user = point
        s._choice()
        s.camera.press(point)

    def _report(s, camera, now):
        s.chosen = None
        if s.points is not None:
            lost = bool(camera._result().lost)
            if s.wait:
                s.wait.lost, g = lost, camera.prototype
                s.wait.sure_of_it = g.sure_of_it if g else not lost
            r = s.choice.step(1000 + now, s.points, camera.focus_point, lost=lost)
            s.point, s.chosen = r.point, (r.point, s.points[r.point][1] if r.valid else None)
        return s.point

    def frame(s, frame, readings, t, scan=None):
        """scan: when the firmware's focus scan ends; it then asks for a new start at the user's point by itself."""
        if scan and t >= scan and not s.scanned:
            s.scanned = True
            s.camera.new_start(s.user)
        due = s.measured is None or t - s.measured >= EVERY - 5
        s.points = readings(t) if due else None
        if due:
            s.measured = t
            g = s.camera.prototype
            if g:                       # the window lies around the follower's last point
                c = pc.window(s.camera.focus_point)
                g.measured(t, {p: v for p, v in s.points.items() if session.in_window(c, p)})
        r = s.camera.live_frame(frame)
        return Record(frame, r, s.chosen)

def run(version, point, frames, times, readings, picture=PICTURE, scan=None, focal=pc.FOCAL):
    loop = Loop(version, point, picture, focal=focal)
    return [loop.frame(f, readings, t, scan) for f, t in zip(frames, times)], loop

def judge(records, spot, true, picture=PICTURE):
    """spot(frame) -> (x, y, visible) of what the user pressed on; true(t) -> its distance."""
    held, seen = None, []
    for r in records:
        focus = None
        if r.chosen is not None:
            new = r.chosen[1] is not None
            held = r.chosen[1] if new else held
            off = None if held is None else (held - true(r.frame.time)) / (RIGHT * DEPTH)
            focus = new, off is not None and abs(off) <= 1, off
        x, y, visible = spot(r.frame)
        seen.append(score.Seen(r.frame.time, x, y, r.frame.size, visible, (r.result.x, r.result.y), not r.result.lost, focus))
    return score.score(seen[1:], guard.chase.BANDS[picture])

def beside(start, first):
    """The spot at `start` on the first frame, which moves and grows with the subject."""
    dx, dy = (start[0] - first.x) / first.size, (start[1] - first.y) / first.size
    return lambda f: (f.x + dx * f.size, f.y + dy * f.size, f.visible)

# --- cases ------------------------------------------------------------------------------------------

SCENES = ('turn:plain:60 turn:hard:60 turn:plain:120 turn:hard:120 turn:hard:60@60 reversal:plain:80 reversal:hard:50 runner:hard:50 '
          'cup:0:40 cup:3:40 cup:3:40:12 dull:hard:60 dullwalk:plain:3 dullwalk:hard:3 lookalike:plain:20 lookalike:hard:60 '
          'hidden:plain:300 hidden:hard:300 hidden:hard:1000 crossing:hard:15 leaves:hard:20 returns:plain:20 returns:hard:20 '
          'grows:hard:1.3 morphs:hard:1000 light:hard:0.6 scan:plain:20 scan:hard:20 scan:hard:60 small:plain:24 small:hard:24 smallwalk:hard:24 shake:hard:4 '
          'comes:hard:30 comes:hard:60 goes:hard:15 goes:hard:30').split()

PER_DEGREE = 17                                 # pixels per degree, 35 mm
STRENGTH = 1.0                                  # of the hand's movement; 0 with --smooth

def held(h, travel=(0, 0), t0=0.):
    """(camera path in pixels, roll in degrees) of a hand.Hand whose turn moves the camera by `travel` pixels from t0 ms on; both 0 at 0 ms."""
    y0, p0, r0 = h.tremor(-t0 / 1000)
    def path(t):
        k, (yaw, pitch, _) = h.progress((t - t0) / 1000), h.tremor((t - t0) / 1000)
        return travel[0] * k + (yaw - y0) * PER_DEGREE, travel[1] * k + (pitch - p0) * PER_DEGREE
    return path, lambda t: h.tremor((t - t0) / 1000)[2] - r0

def turned_by_hand(seed, travel, peak, t0):
    """The same for a turn with this peak speed (pixels per second), and its end in ms, correction included."""
    h = hand.Hand(seed, np.hypot(*travel) / PER_DEGREE, peak / PER_DEGREE, STRENGTH)
    return *held(h, travel, t0), t0 + 1000 * (h.duration + (hand.SETTLE if STRENGTH else 0))

def hand_scene(case, seed):
    """A scene of ultratrack/sim/rebuild/bench.py, hand-held as it makes them, with the point up to a quarter of the subject beside its centre."""
    import bench
    old, bench.SMOOTH = bench.SMOOTH, not STRENGTH
    try:
        w, point, times = bench.make(case, seed)
    finally:
        bench.SMOOTH = old
    dx, dy = np.random.default_rng((seed, 6)).uniform(-.25, .25, 2) * w.size
    for name in ('subject', 'lookalike'):
        f = getattr(w, name)
        if f:
            setattr(w, name, lambda t, f=f: (f(t)[0] + dx, f(t)[1] + dy))
    return w, point, times

SCAN = 100, 250                                 # ms: the focus scan at the start of a press; it is over before the last ms
BLUR = 4                                        # px (sigma) out of focus until then. ASSUMED

def focusing(frame):
    """The frame as the scan leaves it: out of focus first."""
    k = BLUR * (1 - np.clip((frame.time - SCAN[0]) / (SCAN[1] - SCAN[0]), 0, 1))
    if k < .3:
        return frame
    n = int(3 * k) + 1
    w = np.exp(-np.arange(-n, n + 1) ** 2 / (2 * k * k))
    a = frame.image.astype(np.float32)
    for axis in (0, 1):
        pad = np.pad(a, [(n, n) if i == axis else (0, 0) for i in range(3)], 'edge')
        a = sum(v * pad.take(range(i, i + a.shape[axis]), axis) for i, v in enumerate(w / w.sum()))
    return dataclasses.replace(frame, image=np.clip(a + .5, 0, 255).astype(np.uint8))

def scene(case, seed, count=None):
    """(frames, times, point, readings, spot, scan, distance of the subject by time). count: only the first frames.
    comes, goes: the subject moves in depth at this many (f/2) depths of field per second, and its size with it."""
    name, _, rate = case.partition('@')
    if name.startswith('cup'):                  # a plain cup, turned by 10 degrees: contrast, degrees per second, tone against the background
        import slip
        _, contrast, speed, *gap = name.split(':')
        rng = np.random.default_rng((seed, 6))
        s = slip.Scene(seed, float(contrast), 4, gap=float(gap[0]) if gap else None)
        turn, _, end = turned_by_hand(seed, (rng.choice((-1, 1)) * 170, 0), float(speed) * PER_DEGREE, 150)
        at0 = rng.uniform(-.25, .25, 2) * (slip.WIDTH, slip.HEIGHT)
        s.path = lambda t: tuple(np.add(turn(t), at0))
        times = session.frame_times(end + 200, float(rate or 30))
        frames = [s.frame(t) for t in times[:count]]
        at = lambda t: tuple(np.add(s.path(t), (320, 240)))
        surfaces, clean = lambda t: [(*at(t), slip.WIDTH, slip.HEIGHT, NEAR)], copy.copy(s)
        clean.noise = 0
        readings = Readings(surfaces, seed) if MODEL == 'dots' else modelled(
            times, lambda i: clean.frame(times[i]).image, lambda i: rd.from_surfaces(surfaces(times[i]), BACK), seed, NEAR, s.path)
        return frames, times, (6, 3), readings, beside(session.point_xy((6, 3)), frames[0]), None, lambda t: NEAR
    light, scan = name.startswith('light'), name.startswith('scan')            # the light falls to this share within half a second
    depth = {'comes': 1, 'goes': -1}.get(name.split(':')[0], 0)
    w, point, times = hand_scene('turn:' + name.split(':')[1] + ':20' if light or depth else name.replace('scan', 'turn'), seed)
    near = lambda t: NEAR + depth * float(name.split(':')[2]) * DEPTH * min(max(t - 300, 0), 1000) / 1000
    if depth:
        w.grow = lambda t: near(t) / NEAR
        times = session.frame_times(1500, 30)
    if rate:
        times = list(np.arange(0, times[-1] + 1, 1000 / float(rate)))
    def finished(f):
        f = focusing(f) if scan else f
        if light:
            k = 1 - (1 - float(name.split(':')[2])) * np.clip((f.time - 300) / 500, 0, 1)
            f = dataclasses.replace(f, image=np.clip((f.image - (0, 128, 128)) * k + (0, 128, 128) + .5, 0, 255).astype(np.uint8))
        return f
    frames, surfaces, clean = [finished(w.frame(t)) for t in times[:count]], world_surfaces(w, near), copy.copy(w)
    clean.noise, clean.cache = 0, {}
    readings = Readings(surfaces, seed) if MODEL == 'dots' else modelled(
        times, lambda i: finished(clean.frame(times[i])).image, lambda i: rd.from_surfaces(surfaces(times[i]), BACK), seed, NEAR, lambda t: np.negative(w.camera(t)))
    return frames, times, point, readings, beside(session.point_xy(point), frames[0]), SCAN[1] if scan else None, near

def scene_job(a):
    case, seed, versions = a
    frames, times, point, readings, spot, scan, near = scene(case, seed)
    return case, {v: judge(run(v, point, frames, times, readings, scan=scan)[0], spot, near) for v in versions}

class Spot:
    """A fixed point of a rendered scene: what is at pixel (x, y) of frame `first`, `z` metres away along the optical axis."""
    def __init__(s, p, first, x, y, z):
        rc, s.p = scene3d.rc, p
        t, f = rc.frame_time(p, first), rc.focal_px(p.focal)
        pos, yaw, pitch = rc.pose(p, t)
        right, up, ahead = rc.axes(yaw, pitch, rc.roll(p, t))
        s.point = tuple(o + z * (c + (x - 320) / f * a + (240 - y) / f * b) for o, a, b, c in zip(pos, right, up, ahead))

    def at(s, i):
        """(x, y, metres) on frame i."""
        rc = scene3d.rc
        t = rc.frame_time(s.p, i)
        pos, yaw, pitch = rc.pose(s.p, t)
        return rc.project(pos, yaw, pitch, s.point, s.p.focal, rc.roll(s.p, t))

KINDS = 'plain', 'middle', 'detailed'

def start_points(p, frames, depth, numbers):
    """[(kind, focus point, Spot path)] of the focus points on the subject: mostly one surface under the point, about as far as the
    subject, inside the picture all the time. In thirds by how much detail (std of the brightness) the 32 px around them have."""
    f0, found = frames[0], []
    for q in pc.POINTS:
        x, y = session.point_xy(q)
        ix, iy = int(x), int(y)
        if np.hypot(x - f0.x, y - f0.y) > .75 * f0.size:
            continue
        d = depth[0][iy - 8:iy + 9, ix - 8:ix + 9]
        z = float(np.nanmedian(d))
        if not .8 < z / scene3d.rc.truth(p, 0)['distance'] < 1.25 or np.mean(np.abs(d / z - 1) < .05) < .6:
            continue
        spot = Spot(p, numbers[0], x, y, z)
        path = [spot.at(i) for i in numbers]
        if all(40 < u < 600 and 80 < v < 400 for u, v, _ in path):
            found.append((float(f0.image[iy - 16:iy + 16, ix - 16:ix + 16, 0].std()), q, path))
    found.sort(key=lambda v: v[0])
    return [(KINDS[3 * i // len(found)], q, path) for i, (_, q, path) in enumerate(found)]

SPEEDS = 60, 120, 180, 240
STARTS = 2                                      # start points per turn

def turn_jobs(first, hands, versions, full):
    """Rendered turns at 35 mm: hand-held, cut from the cached stills, every hand horizontally and diagonally, and at 120 deg/s once more
    with a scan. full: instead the cached full renders in which the camera also swings and sways in position (reach)."""
    rc, jobs = scene3d.rc, []
    if full:
        import bench
        for f, p in bench.rendered_folders():
            if p['scene'] == 'outdoor' and p.get('reach') and p.get('shake') and p['focal'] == 35 and first <= p['seed'] < first + hands:
                jobs += [('full', p, step, k, p['seed'], versions) for step in (1, 2) for k in range(step)]
        return jobs
    for h in range(first, first + hands):
        for sub in ('flowers', 'fern', ''):
            for v in SPEEDS:
                for d in (False, True):
                    for fps in (30, 60):
                        if sub:
                            p, step = rc.Params('outdoor', 35.0, None, float(v), 60.0, 1 / 500, 2.8, 0.0, d, 0.0, 32, subject=sub, shake=STRENGTH, seed=h), 60 // fps
                        else:
                            p, step = rc.Params('classroom', 35.0, None, float(v), float(fps), 1 / 150, 2.8, 0.0, d, 0.0, 32, shake=STRENGTH, seed=h), 1
                        jobs += [(kind, dataclasses.asdict(p), step, h % step, h, versions) for kind in (('turn', 'scan') if v == 120 and not d else ('turn',))]
    return jobs

def turn_job(a):
    """[(label, scores)], one for each start point; a string if the hand leaves the still."""
    kind, params, step, k, seed, versions = a
    p = scene3d.rc.Params(**params)
    label = f'{kind} {p.subject or p.scene} {p.speed:g} deg/s {p.fps / step:g}/s'
    if kind == 'full':
        load, depth = lambda noise: scene3d.load(scene3d.folder(p), noise, seed, step, k), scene3d.load_depth(scene3d.folder(p), step, k)
    else:
        if not os.path.exists(os.path.join(scene3d.still_path(p), 'still.npz')):
            raise RuntimeError(f'{scene3d.still_path(p)} is missing: render it with ultratrack/sim/scene3d.py first')
        try:
            load, depth = lambda noise: scene3d.turned(p, noise, seed, step, k), scene3d.turn_of(p)[1][k::step]
        except ValueError as e:
            if 'leaves the still' not in str(e):
                raise
            return label, 'the hand leaves the still'
    frames = load(2.)
    numbers, times = [k + step * i for i in range(len(frames))], [f.time for f in frames]
    if p.scene != 'outdoor':
        depth = np.nan_to_num(depth, nan=np.inf)
    starts = start_points(p, frames, depth, numbers)
    if not starts:
        return label, 'no focus point on the subject stays in the picture'
    scanned = (lambda f: focusing(f)) if kind == 'scan' else (lambda f: f)
    frames, dots, out = [scanned(f) for f in frames], DepthReadings(times, depth, seed, p.focal), []
    if MODEL != 'dots':
        pictures, positions = [scanned(f).image[..., 0] for f in load(0)], [rd.from_metres(d, p.focal) for d in depth]
    rng = np.random.default_rng((seed, 31, int(p.speed), p.diagonal if hasattr(p, 'diagonal') else 0))
    for i in rng.permutation(len(starts))[:STARTS]:
        what, point, path = starts[i]
        where = {f.time: (u, v, np.nanmedian(d[int(v) - 4:int(v) + 5, int(u) - 4:int(u) + 5]) > .9 * z, z) for f, d, (u, v, z) in zip(frames, depth, path)}
        near = lambda t: dots.position(where[t][3])
        readings = dots if MODEL == 'dots' else modelled(times, pictures, positions, seed, near(times[0]),
                                                         lambda t: [np.interp(t, times, [q[c] for q in path]) for c in (0, 1)])
        out.append((f'{label}|{what}', {v: judge(run(v, point, frames, times, readings, scan=SCAN[1] if kind == 'scan' else None, focal=p.focal)[0],
                                                 lambda f: where[f.time][:3], near) for v in versions}))
    return label, out

# --- focus point choice alone -----------------------------------------------------------------------

POINT_CASES = [f'invalid:{k}' for k in (0, 30, 50, 70, 80, 90)] + ['approach:0', 'approach:50', 'approach:80', 'hidden:20', 'edge:20', 'replaced:20']
WAITS = {'stock': None, 'wait': lambda: guard.Wait()}             # guard is not there yet while versus.py makes scenes

def point_job(a):
    """The choice with a follower that knows the subject. invalid: the share holds for the subject's points, 10 records at a
    time on average, 20 % elsewhere. approach: 50 depths of field per second. hidden: 0.3 s, follower lost.
    edge: the follower's point lies on the subject's edge. replaced: after 1.5 s another subject, 12 depths behind, stands there."""
    case, seed, versions = a
    kind, share = case.split(':')
    share, rng = float(share) / 100, np.random.default_rng((seed, 21))
    drift, out = rng.uniform(0, 6.28, 2), {}
    choices = {}
    for v in versions:
        w = WAITS[v] and WAITS[v]()
        choices[v] = w, pc.Choice(prevention=w)
    keep = {v: [None, [], [], []] for v in versions}
    bad = rng.random(len(pc.POINTS)) < share
    rest, _ = held(hand.Hand(seed, strength=STRENGTH))
    for i in range(150):
        t = i * 33.3
        at = np.add(rest(t), (320 + 60 * np.sin(t / 900 + drift[0]), 240 + 15 * np.sin(t / 700 + drift[1])))
        near = NEAR + (min(max(t - 1500, 0) * .05, 60) * DEPTH if kind == 'approach' else 0) - (12 * DEPTH if kind == 'replaced' and t > 1500 else 0)
        hidden = kind == 'hidden' and 1500 < t < 1800
        size = 3.5 * session.PITCH
        surfaces = ([(*at, 600, 600, FRONT)] if hidden else []) + [(*at, size, size, near)]
        points = Readings(lambda t: surfaces, seed, .2)(t)
        x = rng.random(len(pc.POINTS))
        bad = np.where(bad, x >= .1, x < .1 * share / (1 - share)) if share else bad & False
        for p, b in zip(pc.POINTS, bad):
            q = session.point_xy(p)
            if abs(q[0] - at[0]) < size / 2 and abs(q[1] - at[1]) < size / 2:
                points[p] = (2, 0) if b else (0, points[p][1] or int(near))
        f = session.nearest_point(at[0] + (size / 2 - 5 if kind == 'edge' else 0), at[1])
        for v, (w, c) in choices.items():
            if w:
                w.lost = hidden
                w.sure_of_it = not hidden
            r, k = c.step(int(1000 + t), points, f, lost=hidden), keep[v]
            d = points[r.point][1] if r.valid else None
            k[0] = d if d is not None else k[0]
            k[2].append(d is not None)
            if not hidden:
                k[1].append(k[0] is not None and abs(k[0] - near) <= RIGHT * DEPTH)
                k[3].append(d is not None and abs(d - near) > RIGHT * DEPTH)
    for v, (_, right, new, hop) in keep.items():
        run_, worst = 0, 0
        for r in right:
            run_ = 0 if r else run_ + 1
            worst = max(worst, run_)
        out[v] = dict(outcome='kept' if not any(hop) else 'back' if right[-1] else 'drift', right=float(np.mean(right)), updates=float(np.mean(new)),
                      wrong=float(np.mean(hop)), worst=worst * 33.3, last=bool(right[-1]))
    return case, out

# --- a new subject ----------------------------------------------------------------------------------

PRESS = 'press:near', 'press:lost', 'replaced:same place'

def press_job(a):
    """ms until the focus is first on the new subject and the follower on it. press: at 600 ms the user presses again on
    another subject, 250 px away and 12 depths behind; 'lost': the first one has left the picture 0.3 s before.
    replaced: no press; at 600 ms the old subject is gone and another one stands in its place."""
    case, seed, versions = a
    import worlds
    new = (9, 3)
    a, b = session.point_xy((4, 3)), session.point_xy(new)
    lost, same = case == 'press:lost', case.startswith('replaced')
    still, roll = held(hand.Hand(seed, strength=STRENGTH))
    first, second = (worlds.World(seed + 50000 * k, 'hard', still, lambda t, q=q: q) for k, q in ((0, a), (1, a if same else b)))
    there = lambda t: t < (300 if lost else 600) if lost or same else True
    w = worlds.World(seed, 'hard', still, lambda t: a if there(t) else (-500, 0), roll=roll)
    w.other = second.fg
    if same:
        w.lookalike, b = (lambda t: a if t >= 600 else (-500, 0)), a
    else:
        w.lookalike = lambda t: b
    moved = lambda t, p: tuple(np.subtract(p, still(t)))
    surfaces = lambda t: ([(*moved(t, a), 80, 80, NEAR)] if there(t) else []) + ([(*moved(t, b), 80, 80, NEAR - 12 * DEPTH)] if not same or t >= 600 else [])
    readings, times, out = Readings(surfaces, seed, back=NEAR - 30 * DEPTH), session.frame_times(3000 if same else 1500, 60), {}
    frames = [w.frame(t) for t in times]
    for v in versions:
        loop, pressed, focus, ok = Loop(v, (4, 3)), False, None, None
        for f, t in zip(frames, times):
            if t >= 600 and not pressed and not same:
                loop.press(new)
                pressed, focus = True, None
            r = loop.frame(f, readings, t)
            if r.chosen and r.chosen[1] is not None:
                focus = r.chosen[1]
            good = t >= 600 and focus is not None and abs(focus - (NEAR - 12 * DEPTH)) <= RIGHT * DEPTH and (
                np.hypot(*np.subtract((r.result.x, r.result.y), moved(t, b))) < 40 and not r.result.lost)
            ok = t - 600 if good and ok is None else ok
        out[v] = dict(outcome='kept' if ok is not None else 'lost', worst=ok if ok is not None else 9999, wrong=0., right=float(ok is not None), updates=1., last=ok is not None)
    return case, out

# --- output -----------------------------------------------------------------------------------------

def point_table(results, versions):
    rows = collections.OrderedDict()
    for label, r in results:
        rows.setdefault(label, []).append(r)
    print('per version: focus right %, measurements that move it to a wrong distance %, records with a measurement %, longest time wrong (ms: median, worst run)')
    print(f'{"":14}' + ''.join(f'| {v:^26}' for v in versions))
    for label, r in rows.items():
        m = lambda v, k: [x[v][k] for x in r]
        print(f'{label:14}' + ''.join(f'| {100 * np.mean(m(v, "right")):5.1f} {100 * np.mean(m(v, "wrong")):4.1f} {100 * np.mean(m(v, "updates")):4.0f} '
                                      f'{np.median(m(v, "worst")):5.0f} {max(m(v, "worst")):5.0f}' for v in versions))

def press_table(results, versions):
    for case in PRESS:
        r = [x for c, x in results if c == case]
        if r:
            print(f'{case:22}' + ' | '.join(f'{v}: {sum(x[v]["last"] for x in r)}/{len(r)}, median {np.median([x[v]["worst"] for x in r]):.0f}, '
                                           f'worst {max(x[v]["worst"] for x in r):.0f} ms' for v in versions))

def _settings(strength, model):
    global STRENGTH, MODEL
    STRENGTH, MODEL = strength, model

def pack(r):
    return dataclasses.asdict(r) if dataclasses.is_dataclass(r) else str(r)

def unpack(r):
    """Scores as they come out of the --save file."""
    if isinstance(r, dict):
        return score.Score(**r) if 'miss' in r else {k: unpack(v) for k, v in r.items()}
    return [(label, unpack(v)) for label, v in r] if isinstance(r, list) else r

def show_scores(results, versions, scenes=None):
    """scenes: for each result what makes its scene another one (ultratrack/sim/seeds.py)."""
    skipped = collections.Counter((label, r) for label, r in results if isinstance(r, str))
    for (label, why), n in sorted(skipped.items()):
        print(f'SKIPPED {n} x {label}: {why}')
    runs = [(*x, s) for (label, r), s in zip(results, scenes or [None] * len(results), strict=True) if not isinstance(r, str) for x in (r if isinstance(r, list) else [(label, r)])]
    results = [x[:2] for x in runs]
    if skipped:
        print(f'SKIPPED in all: {sum(skipped.values())} turns; {len(results)} runs remain')
    if not results:
        return
    rows = [(label.split('|')[0], s, r) for label, r, s in runs]
    print(score.table(seeds.counted(rows) if scenes else [(l, r) for l, _, r in rows], versions))
    if scenes:
        print(seeds.different(rows))
    if '|' in results[0][0]:
        print('\nby the detail under the start point')
        print(score.table([(f'{label.split()[0]} {label.split()[1]}, {label.split("|")[1]}', r) for label, r in results], versions))
    if any(s.error is not None for _, r in results for s in r.values()):
        kept = [(l, r) for l, r in results if all(s.outcome == 'kept' for s in r.values())]
        rows = lambda x: [(l.split('|')[0].rsplit(' ', 1)[0] if '|' in l else l, r) for l, r in x]
        print('\nfocus, all runs\n' + score.focus_table(rows(results), versions))
        if kept:
            print('\nfocus, only the runs in which every version keeps the subject\n' + score.focus_table(rows(kept), versions))
        print()
    print(score.not_as_good([(label.split('|')[0], r) for label, r in results], versions))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('turns', 'scenes', 'points', 'press'))
    ap.add_argument('--cases', help='comma list of beginnings')
    ap.add_argument('--versions')
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--seeds', type=int, default=20)
    ap.add_argument('--full', action='store_true', help='turns: the cached full renders of these seeds instead')
    ap.add_argument('--old-seeds', action='store_true', help='scenes, press: as at first, one background, subject and hand per seed for all cases')
    ap.add_argument('--smooth', action='store_true', help='control: no tremor, an even turn')
    ap.add_argument('--readings', choices=('dots', *rd.SETTINGS), default=MODEL, help='turns, scenes: the model of the focus measurement')
    ap.add_argument('--save', help='append finished runs to this file and skip those in it')
    ap.add_argument('--processes', type=int, default=4)
    a = ap.parse_args()
    _settings(0.0 if a.smooth else STRENGTH, a.readings)
    versions = a.versions.split(',') if a.versions else list(WAITS if a.what == 'points' else VERSIONS)
    chosen = lambda names: [c for c in names if not a.cases or c.startswith(tuple(a.cases.split(',')))]
    numbers, scenes = range(a.first, a.first + a.seeds), None
    if a.what == 'turns':
        run_, jobs, show = turn_job, turn_jobs(a.first, a.seeds, versions, a.full), show_scores
        jobs = [j for j in jobs if not a.cases or f'{j[1]["subject"] or "classroom"}:{j[1]["speed"]:g}'.startswith(tuple(a.cases.split(',')))]
        jobs.sort(key=lambda j: json.dumps(j[1], sort_keys=True))
        scenes = [seeds.rendered(j[1]) for j in jobs]
    else:
        run_, names, show = {'scenes': (scene_job, SCENES, show_scores), 'points': (point_job, POINT_CASES, point_table), 'press': (press_job, PRESS, press_table)}[a.what]
        own = a.what != 'points' and not a.old_seeds        # points draws nothing; its cases are the same readings with more and more missing
        jobs = [(c, seeds.case_seed(c, s) if own else s, versions) for c in chosen(names) for s in numbers]
        scenes = [seeds.drawn(*j[:2]) for j in jobs] if a.what == 'scenes' else None
    t, done = time.time(), {}
    key = lambda j: json.dumps(j if a.readings == 'dots' or a.what in ('points', 'press') else [a.readings, *j], sort_keys=True)
    if a.save and os.path.exists(a.save):
        with open(a.save) as f:
            done = {k: v for k, *v in map(json.loads, f)}
    left = [j for j in jobs if key(j) not in done]
    with Pool(a.processes, _settings, (STRENGTH, a.readings)) as pool:
        for j, r in zip(left, pool.imap(run_, left)):
            done[key(j)] = r
            if a.save:
                with open(a.save, 'a') as f:
                    f.write(json.dumps((key(j), *r), default=pack) + '\n')
    print(f'# {a.what}, readings {a.readings if a.what in ("turns", "scenes") else "dots"}{" SMOOTH CONTROL" if a.smooth else ", see labels" if a.full else f", hand-held (version {hand.VERSION})"}, seeds {a.first}..{a.first + a.seeds - 1}, {time.time() - t:.0f} s')
    show([(label, unpack(r)) for label, r in (done[key(j)] for j in jobs)], versions, *([scenes] if scenes else []))

if __name__ == '__main__':
    main()
