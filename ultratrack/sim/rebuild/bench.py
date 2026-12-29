#!/usr/bin/env python3
"""The rebuild against the original follower and the patches of ultratrack/sim/variants.py, on identical frames.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/bench.py [--cases turn,small] [--seeds 20] [--first 1000] [--who stock,rebuild]
  nice work/venv/bin/python -I ultratrack/sim/rebuild/bench.py --stills          # hand-held turns made from the cached wide stills
  nice work/venv/bin/python -I ultratrack/sim/rebuild/bench.py --rendered        # cached full renders: SMOOTH turns, 2 cm translation; --shaken: hand-held ones

The camera is hand-held in every case (ultratrack/scene/hand.py: tremor and roll as measured, uneven turn, overshoot, correction).
Every case is drawn from its own number (ultratrack/sim/seeds.py); --old-seeds: the seed alone, so all cases of a seed share background, subject and hand.
SMOOTH=1 in the environment gives perfectly even turns, only as a control. Seeds below 1000 were used while building the rebuild; report others. Scenes are synthetic or rendered, not camera images.
Everyone starts on the same pixel: a random place within a quarter of the subject's width of its centre (rendered frames:
the centre and four places beside it), and errors are from that spot. The marks are those of ultratrack/sim/score.py. A frame counts
as a match only if the version says that it sees the subject. The rebuild has a third answer, "held by the scene": it does
not see the subject for certain and gives the place where the surroundings say it is. `rebuild` counts that as lost,
`rebuild+held` as a match, so a wrong place then counts against it.
guard is all+move of ultratrack/sim/guard.py in its closed loop with the choice of focus points (guard_bench.Loop). It alone gets distances, MODELLED
as in guard_bench.py: 20 % of the points without a reading, one measurement per 33 ms. guard-sky: points that see nothing but
an empty background have no reading. guard=VERSION: another version of guard_bench.VERSIONS. The others, rebuild too, get pictures only. --save keeps every frame, so runs can be marked again.
"""
import argparse, dataclasses, glob, json, os, sys, time
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import struct
import photos
import chase, session, variants, anchor, slip, hand, birds, flock, score, seeds, guard, guard_bench
from worlds import World
from session import point_xy

DT = 33.3                               # ms per frame: speeds below are pixels of 640 per frame at this rate
COUNT = bool(os.environ.get('COUNT'))      # count the original's instructions, twice as slow
SMOOTH = bool(os.environ.get('SMOOTH'))
HELD = 'rebuild', 'rebuild+held'
WHO = 'stock', 'movement', 'check', 'both', 'rebuild'

def eased(a, b, t0, length):
    """From a to b between t0 and t0 + length; the peak speed is pi/2 times the mean."""
    def f(t):
        u = min(max((t - t0) / length, 0), 1)
        k = (1 - np.cos(np.pi * u)) / 2
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
    return f

def path(points):
    """Straight lines through [(ms, x, y)], constant outside."""
    t_, x_, y_ = zip(*points)
    return lambda t: (float(np.interp(t, t_, x_)), float(np.interp(t, t_, y_)))

PER_DEGREE = 17                         # pixels per degree at 35 mm

def held(seed, path, degrees=0.0, speed=1.0, start=0.0, strength=1.0):
    """(camera path in pixels, roll in degrees) of a hand: the turn along path(progress) and the tremor, both 0 at t = 0."""
    h = hand.Hand(seed, degrees, speed, strength)
    at = lambda t: (t - start) / 1000
    y0, p0, r0 = h.tremor(at(0))
    def camera(t):
        (yaw, pitch, _), (x, y) = h.tremor(at(t)), path(h.progress(at(t)), t)
        return x + (yaw - y0) * PER_DEGREE, y + (pitch - p0) * PER_DEGREE
    camera.held = True
    return camera, (lambda t: h.tremor(at(t))[2] - r0), start + (h.duration + hand.SETTLE) * 1000

def with_tremor(seed, path, strength=1.0):
    """(camera path, roll) of a path(t) in pixels that is not hand-held yet; one that is raises, so nobody shakes twice."""
    if getattr(path, 'held', False):
        raise ValueError('this path already has the hand in it')
    camera, roll, _ = held(seed, lambda k, t: path(t), strength=strength)
    return camera, roll

def recompose(rng, peak, travel=350):
    """(camera path, focus point, end ms) of a turn that moves the subject across the picture."""
    side = rng.choice((-1, 1))
    point = (2, 3) if side < 0 else (10, 3)
    length = max(travel * np.pi / 2 / peak, 1.2) * DT
    t0, up = 100 + rng.uniform(0, DT), rng.uniform(-70, 70)
    if SMOOTH:
        return eased((0, 0), (side * travel, up), t0, length), point, t0 + length
    camera, roll, end = held(int(rng.integers(1 << 30)), lambda k, t: (side * travel * k, up * k), travel / PER_DEGREE,
                                    travel / PER_DEGREE * np.pi / 2 / length * 1000, t0)
    camera.roll = roll
    return camera, point, end

def tremble(rng, size=3):
    a, p = rng.uniform(.5, 1, 4) * size, rng.uniform(0, 6, 4)
    return lambda t: (a[0] * np.sin(t / 90 + p[0]) + a[1] * np.sin(t / 37 + p[1]), a[2] * np.sin(t / 80 + p[2]) + a[3] * np.sin(t / 41 + p[3]))

def add(*fs):
    return lambda t: tuple(np.sum([f(t) for f in fs], axis=0))

def make(case, seed):
    """(World, focus point, times). case: name:kind:number, @60 for 60 pictures a second instead of 30 (speeds stay per 33.3 ms), and %0.5
    for another picture noise than the usual 2."""
    case, _, noise = case.partition('%')
    case, _, rate = case.partition('@')
    name, kind, v = (case.split(':') + ['', '0'])[:3]
    v = float(v)
    rng = np.random.default_rng((seed, 5))
    still, end, kw = tremble(rng, 1), 900, {}
    cam, point, subj = still, (6, 3), None
    home = lambda: (lambda t, p=point_xy(point): p)
    if name == 'turn':
        cam, point, stop = recompose(rng, v); end = stop + 250
    elif name == 'reversal':            # out for three frames, back at once, constant speed
        t0, s = 100 + rng.uniform(0, DT), rng.choice((-1, 1))
        cam = path([(t0, 0, 0), (t0 + 3 * DT, 3 * v * s, 0), (t0 + 6 * DT, 0, 0)]); end = t0 + 6 * DT + 250
    elif name == 'shake':
        cam, end = tremble(rng, v), 2000
    elif name == 'runner':              # still camera; the subject crosses the picture and stops
        s = rng.choice((-1, 1)); point = (2, 3) if s > 0 else (10, 3)
        t0, (x, y) = 100 + rng.uniform(0, DT), point_xy(point)
        subj = path([(t0, x, y), (t0 + 350 / v * DT, x + s * 350, y + rng.uniform(-60, 60))]); end = t0 + 350 / v * DT + 250
    elif name == 'panwalk':             # the turn, while the subject walks v pixels per frame through the scene
        cam, point, stop = recompose(rng, 60)
        x, y = point_xy(point); s = rng.choice((-1, 1))
        subj = path([(100, x, y), (stop, x + s * v * (stop - 100) / DT, y)]); end = stop + 250
    elif name == 'lookalike':           # a similar one beside it; turn and own small movement
        cam, point, stop = recompose(rng, v); end = stop + 400
        x, y = point_xy(point); s = rng.choice((-1, 1))
        kw = dict(lookalike=lambda t: (x + s * 95, y), likeness=.85)
        subj = path([(100, x, y), (end, x - s * 25, y)])
    elif name == 'hidden':              # covered for v ms during a slow turn
        cam, point, stop = recompose(rng, 25); a = 250 + rng.uniform(0, 60)
        kw = dict(cover=lambda t: a < t < a + v); end = max(stop, a + v) + 300
    elif name == 'walkhidden':          # walks behind something fixed, which hides it for v ms; still camera
        s, pace = rng.choice((-1, 1)), 1.4 * 80 / v             # World: hidden within .7 of the size
        subj = path([(100, 320 - s * 150, 240), (100 + 310 / pace, 320 + s * 160, 240)]); end = 100 + 310 / pace + 100
        point = session.nearest_point(320 - s * 150, 240)
        kw = dict(front=lambda t: (320 - s * 10, 240))
    elif name == 'crossing':            # something else passes in front
        t0 = 200 + rng.uniform(0, 60); s = rng.choice((-1, 1))
        kw = dict(front=path([(0, 320 - s * 500, 240), (t0, 320 - s * 200, 240), (t0 + 400 / v * DT, 320 + s * 200, 240), (t0 + 1000 / v * DT, 320 + s * 800, 240)]))
        end = t0 + 400 / v * DT + 300
    elif name == 'small':               # v pixels wide, turn of 60 pixels per frame
        cam, point, stop = recompose(rng, 60); end = stop + 250; kw = dict(size=int(v))
    elif name == 'smallwalk':           # small and moving 3 pixels per frame against the background
        cam = tremble(rng, 2); kw = dict(size=int(v)); end = 1500; s = rng.choice((-1, 1))
        subj = path([(100, 320, 240), (1500, 320 + s * 3 * 1400 / DT, 240 + rng.uniform(-40, 40))])
    elif name == 'dull':                # hardly any texture, dim light; v = peak of the turn
        cam, point, stop = recompose(rng, v); end = stop + 300; kw = dict(contrast=.12, noise=6.0)
    elif name == 'dullwalk':            # the same moving v pixels per frame before a still camera
        s = rng.choice((-1, 1)); kw = dict(contrast=.12, noise=6.0); end = 1300
        subj = path([(100, 320, 240), (1200, 320 + s * v * 1100 / DT, 240)])
    elif name == 'gaps':                # three of eight frames missing, as around the shots of a burst
        cam, point, stop = recompose(rng, v); end = stop + 300
    elif name == 'leaves':              # goes out of the picture for good
        subj = path([(200, 320, 240), (200 + 420 / v * DT, 320 + 420, 240)]); end = 1800
    elif name == 'returns':             # goes out and comes back 0.7 s later where it left
        a = 200 + 420 / v * DT
        subj = path([(200, 320, 240), (a, 740, 240), (a + 700, 740, 240), (a + 700 + 420 / v * DT, 320, 240)]); end = a + 1000 + 420 / v * DT
    elif name == 'flicker':
        cam, point, stop = recompose(rng, v); end = stop + 250; kw = dict(flicker=.15)
    elif name == 'flat':                # nothing to measure behind the subject, which moves v pixels per frame
        s = rng.choice((-1, 1)); kw = dict(flat=True); end = 900
        subj = path([(100, 320, 240), (900, 320 + s * min(v * 24, 240), 240)])
    elif name == 'grows':               # v times as large within a second
        kw = dict(grow=lambda t: 1 + (v - 1) * min(max(t - 200, 0) / 1000, 1)); end = 1500
    elif name == 'morphs':              # turns: its texture becomes another one within v ms, while it moves slowly
        kw = dict(morph=lambda t: min(max(t - 200, 0) / v, 1)); end = v + 500
        s = rng.choice((-1, 1)); subj = path([(200, 320, 240), (v + 200, 320 + s * 90, 240)])
    else:
        raise ValueError(case)
    roll = getattr(cam, 'roll', None)
    if SMOOTH:
        cam = add(cam, still) if cam is not still else cam
    elif not getattr(cam, 'held', False):
        cam, roll = with_tremor((seed, name).__repr__(), cam)
    times = list(np.arange(0, end, 1000 / float(rate) if rate else DT))
    if name == 'gaps':
        times = [t for i, t in enumerate(times) if i < 4 or i % 8 < 5]
    if noise:
        kw['noise'] = float(noise)
    return World(seed, kind, cam, subj or home(), roll=roll, **kw), point, times

CASES = ([f'turn:{k}:{v}' for k in ('plain', 'hard') for v in (60, 120, 200)] +
         [f'reversal:{k}:{v}' for k in ('plain', 'hard') for v in (50, 80)] +
         [f'runner:{k}:{v}' for k in ('plain', 'hard') for v in (20, 50, 90)] +
         ['panwalk:hard:10', 'panwalk:hard:25', 'lookalike:plain:20', 'lookalike:hard:60', 'hidden:plain:300', 'hidden:hard:300', 'hidden:hard:800',
          'crossing:plain:15', 'crossing:hard:15', 'crossing:plain:6', 'crossing:hard:6'] + [f'small:{k}:{v}' for k in ('plain', 'hard') for v in (16, 24, 40)] +
         [f'smallwalk:{k}:{v}' for k in ('plain', 'hard') for v in (16, 24, 40)] +
         ['dull:plain:60', 'dull:hard:60', 'dullwalk:plain:3', 'dullwalk:hard:3', 'gaps:plain:60', 'gaps:hard:60', 'leaves:plain:20', 'leaves:hard:20',
          'returns:plain:20', 'returns:hard:20', 'flicker:hard:60', 'shake:plain:3', 'shake:hard:8',
          'flat:plain:10', 'grows:plain:1.8', 'grows:hard:1.8', 'morphs:plain:1000', 'morphs:hard:1000',
          'same:0', 'same:3', 'nodetail:0', 'covered:95', 'covered:140'] +
         [f'bird:clear:{v}' for v in (25, 35, 50, 70, 90, 130, 215)] + [f'bird:{k}:90' for k in birds.KINDS[1:]] + ['bird:trees:50', 'bird:cloud:50'])
CASES += (['walkhidden:plain:800', 'walkhidden:hard:800'] + [f'bird:clear:{v}:0.5' for v in (35, 50, 90, 130)] +
          [f'{c}@60' for c in ('hidden:hard:300', 'hidden:hard:800', 'lookalike:plain:20', 'lookalike:hard:60', 'runner:hard:50', 'runner:hard:90',
                               'dullwalk:plain:3', 'dullwalk:hard:3', 'walkhidden:plain:800', 'walkhidden:hard:800')])

class ExactStart:
    """Starts on an exact pixel. The original starts on a focus point, about a pixel beside its centre, and a single pixel
    can decide how it ends. Restarts after a loss are the camera's own."""
    def __init__(s, start, picture, **kw):
        s.exact = start
        super().__init__(session.nearest_point(*start), picture=picture, **kw)

    def _to_follower(s, msg, payload):
        if msg == 0x174a and payload[0] == 1 and not s.following and s.exact:
            payload = bytearray(payload)
            struct.pack_into('<II', payload, 0x48, *s.exact)
            payload, s.exact = bytes(payload), None
        super()._to_follower(msg, payload)

class Camera(ExactStart, session.Camera):
    def __init__(s, start, picture, **kw):
        super().__init__(start, '4:3' if picture == '16:9' else picture, **kw)
        if picture == '16:9':
            s.uc.mem_write(session.ASPECT, struct.pack('<HH', 9, 16))

class GuardedCamera(ExactStart, guard.GuardedCamera):
    pass

def guard_loop(start, picture, version='all+move'):
    """guard_bench.Loop of this version, started on this pixel."""
    loop = guard_bench.Loop(version, session.nearest_point(*start), picture)
    loop.camera = GuardedCamera(start, picture, prototype=guard.Guard(loop.parts), restart_point=loop._report)
    return loop

def frame_surfaces(frames, size=None):
    """Distances for guard_bench.Readings from the frames alone: the subject (size: width, height; else as large as the marks take
    it), or while it is hidden something in front of it, 1.4 times as large as in World."""
    at = {f.time: f for f in frames}
    def surfaces(t):
        f = at[t]
        w, h = size or (f.size, f.size)
        out = [(f.x, f.y, w, h, guard_bench.NEAR)]
        return out if f.visible else [(f.x, f.y, 1.4 * w, 1.4 * h, guard_bench.FRONT)] + out
    return surfaces

def readings_of(surfaces, seed, empty=False):
    """empty: the background has no detail, so a point that sees only that has no reading, and one that sees any of the subject measures it."""
    if not empty:
        return guard_bench.Readings(surfaces, seed)
    return EmptyBackground(surfaces, seed)

class EmptyBackground(guard_bench.Readings):
    def __call__(s, t):
        rng, seen, half, out = np.random.default_rng((s.seed, 11, int(t * 10))), s.surfaces(t), session.PITCH / 2, {}
        for p, bad, n in zip(guard_bench.pc.POINTS, rng.random(len(guard_bench.pc.POINTS)) < s.invalid, rng.normal(0, s.noise * guard_bench.DEPTH, len(guard_bench.pc.POINTS))):
            x, y = session.point_xy(p)
            d = next((d for cx, cy, w, h, d in seen if abs(x - cx) < w / 2 + half and abs(y - cy) < h / 2 + half), None)
            out[p] = (2, 0) if bad or d is None else (0, int(d + n))
        return out

BANDS = {'3:2': chase.BAND, '16:9': 60, '4:3': 0}

def follow(who, frames, start, picture='3:2', readings=None):
    """readings: for guard, {version: distances(t)} or one for all. [(x, y, 1 seen / 2 held by the scene / 0 lost, instructions)] per frame."""
    if who == 'rebuild':
        t = anchor.Tracker(start, band=BANDS[picture])
        rs = [t.step(f.image, f.time) for f in frames]
        return [(r.x, r.y, {anchor.LOCKED: 1, anchor.ANCHORED: 2}.get(r.state, 0), r.instructions) for r in rs]
    if who.startswith('guard'):
        kind, _, version = who.partition('=')
        loop = guard_loop(start, picture, version or 'all+move')
        rs = [loop.frame(f, readings[kind] if isinstance(readings, dict) else readings, f.time).result for f in frames]
        return [(r.x, r.y, int(not r.lost and loop.camera.following), r.instructions) for r in rs]
    c = Camera(start, picture, prototype=variants.PROTOTYPES[who](), count=COUNT)
    rs = [c.live_frame(f) for f in frames]
    return [(r.x, r.y, int(not r.lost and c.following), r.instructions) for r in rs]

def beside(frame, dx, dy, height=1.0):
    """The pixel (dx, dy) subject widths from the subject's centre."""
    return int(round(frame.x + dx * frame.size)), int(round(frame.y + dy * frame.size * height))

def trace(who, frames, start, picture='3:2', readings=None):
    """The run as plain numbers: band, truth [time, spot x, y, size, visible] and per version what follow() gives."""
    first = frames[0]
    ox, oy = (start[0] - first.x) / first.size, (start[1] - first.y) / first.size
    return dict(band=BANDS[picture], truth=[[f.time, f.x + ox * f.size, f.y + oy * f.size, f.size, bool(f.visible)] for f in frames],
                out={n: follow(n, frames, start, picture, readings) for n in who})

def marks(run):
    """{version: score.Score}; None if the spot is never far enough inside the picture."""
    out = {}
    for n, o in run['out'].items():
        for name, match in ((n, (1,)), (HELD[1], (1, 2)))[:1 + (n == HELD[0])]:
            try:
                out[name] = score.score([score.Seen(*map(float, t[:4]), t[4], (x, y), f in match) for t, (x, y, f, _) in zip(run['truth'][1:], o[1:])], run['band'])
            except ValueError:
                return None
    return out

def bird_frames(case, seed):
    """case: bird:kind:span, and the noise of the picture if it is not 2; for the kinds of flock.py how much the hand shakes."""
    _, kind, span, *noise = case.split(':')
    if kind in flock.KINDS:
        return flock.frames(seed, kind, int(span), *map(float, noise))
    return birds.frames(seed, kind, int(span), noise=float(noise[0]) if noise else 2.)

def photo(case, seed):
    """case: photo:panorama.number:turn (photos.py). Held still for a second, or a turn as in `make`."""
    _, what, v = case.split(':')
    name, _, number = what.partition('.')
    rng = np.random.default_rng((seed, 5))
    if float(v):
        cam, point, stop = recompose(rng, float(v)); end, roll = stop + 250, cam.roll
    else:
        point, end = (6, 3), 1000
        cam, roll = with_tremor((seed, 'photo').__repr__(), tremble(rng, 1))
    w = photos.Photo(name, int(number), seed, cam, point_xy(point), roll)
    return [w.frame(t) for t in np.arange(0, end, DT)]

def press_beside(seed):
    """How far beside the subject the press is, pixels: the camera's focus points are 45 pixels apart, so up to 22 in each direction."""
    return np.random.default_rng((seed, 31)).uniform(-22, 22, 2)

def synthetic(a):
    """A case that ends in +press is pressed on beside the subject's centre, by press_beside."""
    label, seed, who = a
    case, _, press = label.partition('+')
    rng = np.random.default_rng((seed, 6))
    if case.startswith('bird'):
        frames, picture, height = bird_frames(case, seed), '3:2', 0.0      # start on the body
        surfaces = frame_surfaces(frames)
    elif case.startswith('photo'):
        frames, picture, height = photo(case, seed), '3:2', 1.0
        surfaces = frame_surfaces(frames)
    elif case.split(':')[0] in SLIP:
        frames, picture, height = plain(case, seed), '16:9', .7
        surfaces = frame_surfaces(frames, (slip.WIDTH, slip.HEIGHT))
    else:
        w, _, times = make(case, seed)
        frames, picture, height = [w.frame(t) for t in times], '3:2', 1.0
        surfaces = guard_bench.world_surfaces(w)
    start = beside(frames[0], *rng.uniform(-.25, .25, 2) * (.4 if case.startswith('bird') else 1), height)
    if press:
        start = tuple(int(round(v + d)) for v, d in zip((frames[0].x, frames[0].y), press_beside(seed)))
    return label, trace(who, frames, start, picture, {'guard': readings_of(surfaces, seed), 'guard-sky': readings_of(surfaces, seed, True)})

SLIP = 'same', 'nodetail', 'covered'

def plain(case, seed):
    """The hard cases of the follower slipping off a dim subject, 16:9. same:contrast: before a plain background of its
    colour; nodetail:contrast: before the usual one; covered:pixels: something fills the view for 0.85 s, meanwhile the
    picture moves by that much."""
    name, v = case.split(':')
    rate, length, hide = 30, 900, None
    if name == 'covered':
        hide = (150, 1000); length = 1800
        path = slip.once(200, float(v))
    else:
        path = slip.turn(40)
    if not SMOOTH:                      # these scenes cannot roll; the tremor is that of a turn (five times the still one)
        path, _ = with_tremor((seed, name).__repr__(), path, 1 + hand.GROWTH[0] * (name != 'covered'))
    if name == 'covered':
        sc = slip.Scene(seed, 8, 4, path, 8, hide=hide)
    else:
        sc = slip.Scene(seed, float(v), 4, path, 8, gap=12 if name == 'same' else None)
    frames = [sc.frame(t) for t in session.frame_times(length, rate)]
    return [dataclasses.replace(f, visible=not (hide and hide[0] <= f.time < hide[1])) for f in frames]

def rendered_folders():
    import scene3d
    out = []
    for f in sorted(glob.glob(os.path.join(scene3d.CACHE, '*', 'truth.json'))):
        with open(f) as h:
            p = json.load(h).get('params', {})
        if not p.get('mask') and not any(m in f for m in ('marker', 'silhouette', 'visible')) and p.get('scene') in ('classroom', 'outdoor'):
            out.append((os.path.dirname(f), p))
    return out

def rendered(a):
    import scene3d
    folder, p, seed, step, skip, who = a
    frames = scene3d.load(folder, 2.0, seed, step, skip)
    outdoor = p['scene'] == 'outdoor'
    start = beside(frames[0], *((0, 0), (-.25, 0), (.25, 0), (0, -.25), (0, .25))[seed % 5])
    label = f'{p["scene"]} {p.get("subject", "")} f{p["focal"]:g} {p["fps"] / step:g}/s {p["speed"]:g}deg/s{" hand" if p.get("hand") else ""}'
    readings = guard_bench.DepthReadings([f.time for f in frames], scene3d.load_depth(folder, step, skip), seed) if outdoor and any(w.startswith('guard') for w in who) else None
    return label, trace(who, frames, start, '3:2' if outdoor else '4:3', readings)

SMOOTH_FRAMES = False

STILLS = [(scene, subject, 35., speed) for scene, subject in (('classroom', ''), ('outdoor', 'flowers'), ('outdoor', 'fern')) for speed in (120., 240., 360.)]

def from_still(a):
    """A hand-held turn made from a cached wide still, 1/125 s exposure as the live image probably has at most."""
    import scene3d
    (scene, subject, focal, speed), seed, rate, who = a
    if 'guard' in who:
        raise ValueError('guard on stills: use ultratrack/sim/guard_bench.py turns')
    p = scene3d.rc.Params(scene, focal, None, speed, 60.0, 1 / 125, 2.8, 0.0, seed % 2 == 1, subject=subject, samples=32,
                          shake=0.0 if SMOOTH else 1.0, seed=0 if SMOOTH else seed)
    if not os.path.exists(os.path.join(scene3d.still_path(p), 'still.npz')):
        raise RuntimeError(f'not rendered: {scene3d.still_path(p)}')
    label = f'{scene} {subject} f{focal:g} {rate}/s {speed:g}deg/s'
    try:
        frames = scene3d.turned(p, 2.0, seed, 60 // rate, seed // 2 % (60 // rate))
    except ValueError as e:             # this hand leaves the still
        return label, None
    start = beside(frames[0], *((0, 0), (-.25, 0), (.25, 0), (0, -.25), (0, .25))[seed % 5])
    return label, trace(who, frames, start, '3:2' if scene == 'outdoor' else '4:3')

def table(results, who, scenes):
    """scenes: for each result what makes its scene another one (ultratrack/sim/seeds.py)."""
    print('SMOOTH movement (control)' if SMOOTH else 'hand-held movement (ultratrack/scene/hand.py)' if not SMOOTH_FRAMES else 'cached SMOOTH turns with translation')
    names = [m for w in who for m in (HELD if w == HELD[0] else (w,))]
    marked = [(label, run and marks(run), s) for (label, run), s in zip(results, scenes, strict=True)]
    print(f'{sum(r is None for _, r in results)} left out: the hand moved beyond the still; '
          f'{sum(m is None for _, m, _ in marked) - sum(r is None for _, r in results)} left out: the spot is never inside the picture')
    marked = [(l, s, m) for l, m, s in marked if m]
    print(score.table(seeds.counted(marked), names))
    print(seeds.different(marked))
    print(score.not_as_good([(l, m) for l, _, m in marked], names))
    for w in who:
        c = [max(o[3] for o in run['out'][w]) for _, run in results if run]
        if max(c):
            print(f'{w}: dearest frame of a sequence, million instructions: median {np.median(c) / 1e6:.2f}, most {max(c) / 1e6:.2f}')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cases', help='only cases starting with one of these')
    ap.add_argument('--who', default=','.join(WHO))
    ap.add_argument('--seeds', type=int, default=20)
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--processes', type=int, default=4)
    ap.add_argument('--rendered', action='store_true')
    ap.add_argument('--stills', action='store_true')
    ap.add_argument('--shaken', action='store_true', help='--rendered: only the full renders with hand-held movement')
    ap.add_argument('--dirs', default='diag,hor', help='--rendered: diagonal turns were used while building, horizontal ones not')
    ap.add_argument('--old-seeds', action='store_true', help='drawn scenes as at first: one background, subject and hand per seed for all cases')
    ap.add_argument('--save', help='append every finished sequence to this file, and skip those already in it')
    a = ap.parse_args()
    who, t = a.who.split(','), time.time()
    global SMOOTH_FRAMES
    SMOOTH_FRAMES = a.rendered and not a.shaken
    if a.stills:
        jobs = [(c, a.first + s, rate, who) for c in STILLS if not a.cases or ' '.join(c[:2]).startswith(tuple(a.cases.split(',')))
                for s in range(a.seeds) for rate in (60, 30)]
        run, scene_of = from_still, lambda j: (j[0][0], j[0][1], j[1])
    elif a.rendered:
        jobs = [(d, p, a.first + s, step, k, who) for d, p in rendered_folders() if bool(p.get('shake')) == a.shaken for step in ((1, 2) if p['scene'] == 'outdoor' else (1,))
                for k in range(step) for s in range(a.seeds) if ('diag' if p['diagonal'] else 'hor') in a.dirs.split(',')]
        if a.cases:
            jobs = [j for j in jobs if j[1]['scene'] in a.cases.split(',')]
        run, scene_of = rendered, lambda j: seeds.rendered(j[1])
    else:
        names = [c for c in CASES if not a.cases or c.startswith(tuple(a.cases.split(',')))]
        names += [c for c in (a.cases or '').split(',') if '%' in c or '@' in c and c not in names]
        number = (lambda c, s: s) if a.old_seeds else seeds.case_seed
        jobs, run, scene_of = [(c, number(c, a.first + s), who) for c in names for s in range(a.seeds)], synthetic, lambda j: seeds.drawn(*j[:2])
    done = {}
    if a.save and os.path.exists(a.save):
        with open(a.save) as f:
            done = {k: (label, r) for k, label, r in map(json.loads, f)}
    key = lambda j: json.dumps(j, sort_keys=True, default=float)
    left = [j for j in jobs if key(j) not in done]
    import fast
    with Pool(a.processes, fast.enable) as pool:
        for j, (label, r) in zip(left, pool.imap(run, left, 2 if a.stills else 1)):
            done[key(j)] = label, r
            if a.save:
                with open(a.save, 'a') as f:
                    f.write(json.dumps((key(j), label, r), default=float) + '\n')
    results = [done[key(j)] for j in jobs]
    print(f'# seeds {a.first}..{a.first + a.seeds - 1}, {time.time() - t:.0f} s')
    table(results, who, [scene_of(j) for j in jobs])

if __name__ == '__main__':
    main()
