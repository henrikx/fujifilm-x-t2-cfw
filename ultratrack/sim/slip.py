#!/usr/bin/env python3
"""Does the original follower slip off a plain subject? Controlled test with a synthetic one.

One flat world (soft background, a subject on it) seen by a turning camera, 16:9.
Contrast is the spread (standard deviation, luma levels) of what is on the subject, noise the spread per pixel of
the 640 wide image. All of it is ASSUMED; how much noise the camera's reduced live image has is not known.
"""
import dataclasses, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chase, clip, pan, session, variants
from chase import Frame

WIDTH, HEIGHT = 160, 124                        # subject: 3.6 x 2.8 focus points
PW, PH, TOP = 640, 360, 60                      # the 16:9 picture, and its first row in the follower's 640x480 image
PER_DEGREE = 17                                 # pixels per degree at 35 mm
LUMA, BLUE, RED = 60, 120, 165                  # a dark red subject (Y, Cb, Cr)
REACH = 330                                     # the world goes this far beyond the picture on every side
PITCH = session.PITCH

def blur(a, sigma):
    """Three box blurs, close to a gaussian of this sigma."""
    n = int(round(np.sqrt(4 * sigma * sigma + 1) / 2)) * 2 + 1
    if n < 3:
        return a
    for axis in (0, 1):
        for _ in range(3):
            p = np.pad(a, [(n // 2 + 1, n // 2) if k == axis else (0, 0) for k in (0, 1)], mode='edge').cumsum(axis)
            a = (np.take(p, range(n, p.shape[axis]), axis) - np.take(p, range(p.shape[axis] - n), axis)) / n
    return a

def hand(seed):
    """Small slow movement of a hand-held camera: about 1 degree per second at most."""
    k = np.random.default_rng((seed, 5)).uniform(0, 6.28, 4)
    return lambda t: (6 * np.sin(t / 420 + k[0]) + 3 * np.sin(t / 170 + k[1]),
                      5 * np.sin(t / 510 + k[2]) + 2 * np.sin(t / 150 + k[3]))

def turn(degrees, sweep=170):
    """To and fro, `sweep` pixels to each side of the start, at up to this many degrees per second."""
    w = degrees * PER_DEGREE / 1000 / sweep
    return lambda t: (sweep * np.sin(w * t), 0.)

def once(degrees, pixels, start=200):
    """One turn that moves the picture by `pixels`, at up to `degrees` per second, then rest."""
    long = np.pi / 2 * pixels / (degrees * PER_DEGREE) * 1000
    def path(t):
        u = min(max((t - start) / long, 0), 1)
        return pixels * (1 - np.cos(np.pi * u)) / 2, 0.
    return path

class Scene:
    def __init__(s, seed, contrast=5, noise=4, path=None, defocus=8, exposure=8.0, subject_luma=LUMA, edge=2.0,
                 gap=None, rack=None, tint=0, hide=None):
        """path(t) -> offset (x, y) of the subject from the picture's centre, pixels. defocus: blur of the background;
        edge: blur of the subject's outline and marks. gap: the background has the subject's colour, is as good as plain
        (contrast 3) and this many levels brighter; tint: and
        its Cr this much lower. rack: (from, to) ms in which the lens focuses on the background.
        hide: (from, to) ms in which something fills the picture."""
        rng = np.random.default_rng(seed)
        s.seed, s.noise, s.exposure = seed, noise, exposure
        move, wobble = path or (lambda t: (0., 0.)), hand(seed)
        s.path = lambda t: tuple(np.add(move(t), wobble(t)))
        h, w = PH + 2 * 60, PW + 2 * REACH
        back = np.stack([pan.noise_texture(rng, h, w, 40, 1.1), pan.noise_texture(rng, h, w, 64, .25),
                         pan.noise_texture(rng, h, w, 64, .3)], 2)
        if gap is not None:
            b = back[..., 0] - 128
            back = np.stack([subject_luma + gap + b * 3 / b.std(), np.full((h, w), float(BLUE)), np.full((h, w), float(RED - tint))], 2)
        sharp, back = back, np.stack([blur(back[..., k], defocus) for k in range(3)], 2)
        y, x = np.mgrid[:h, :w].astype(float)
        s.center = w / 2, h / 2
        shape = ((np.abs(x - w / 2) / (WIDTH / 2)) ** 5 + (np.abs(y - h / 2) / (HEIGHT / 2)) ** 5 < 1).astype(float)
        mark = pan.noise_texture(rng, h, w, 16, 1.) - 128
        mark *= contrast / mark[shape > 0].std()
        def world(back, edge, inner):
            a, m = blur(shape, edge)[..., None], blur(mark, inner)
            front = np.stack([subject_luma + m, np.full_like(m, BLUE), np.full_like(m, RED)], 2)
            return (back * (1 - a) + front * a).astype(np.float32)
        s.hide, s.front = hide, np.stack([170 + .4 * (back[..., 0] - 128), 0 * back[..., 0] + 100, 0 * back[..., 0] + 125], 2)
        s.world, s.rack = world(back, edge, edge / 2), rack
        if rack:
            s.racked = world(sharp, defocus, defocus)

    def frame(s, t):
        t = float(t)
        dx, dy = s.path(t)
        left, top = s.center[0] - PW / 2 - dx, s.center[1] - PH / 2 - dy
        smear = np.hypot(*np.subtract(s.path(t + s.exposure / 2), s.path(t - s.exposure / 2)))
        n = max(int(round(smear)), 1)
        pad = n // 2 + 1
        ys = np.clip(np.arange(PH) + top, 0, None)
        xs = np.arange(-pad, PW + pad) + left
        hidden = s.hide and s.hide[0] <= t < s.hide[1]
        pic = pan.sample(s.front if hidden else s.world, ys, xs)
        if s.rack and not hidden:                                      # 100 ms to get there and back
            k = np.clip(min(t - s.rack[0], s.rack[1] - t) / 100, 0, 1)
            pic = pic * (1 - k) + pan.sample(s.racked, ys, xs) * k if k else pic
        if n > 1:                                       # movement is close to horizontal whenever it is fast
            c = np.pad(pic.cumsum(1), ((0, 0), (1, 0), (0, 0)))
            pic = (c[:, n:] - c[:, :-n]) / n
            pic = pic[:, pad - n // 2:]
        else:
            pic = pic[:, pad:]
        pic = pic[:, :PW]
        if s.noise:
            rng = np.random.default_rng((s.seed, int(t * 1000), 9))
            pic = pic + rng.normal(0, s.noise, pic.shape) * (1, .6, .6)
        img = np.empty((480, 640, 3), np.uint8)
        img[:] = 0, 128, 128                            # ASSUMED: black above and below the picture
        img[TOP:TOP + PH] = np.clip(pic + .5, 0, 255)
        return Frame(img, int(round(t)), 320 + dx, 240 + dy, WIDTH, True)

@dataclasses.dataclass
class Path:
    drift: np.ndarray       # focus points between the result and the spot on the subject it started on
    outside: np.ndarray     # the result is beyond the subject's outline
    lost: np.ndarray        # the follower reports no match
    starts: list            # times of its starts (the first and those after a loss)
    start_off: np.ndarray   # focus points from the subject's centre to each start (larger of the two axes)
    at: np.ndarray          # result, pixels
    off: np.ndarray         # focus points between the result and the subject's centre (larger of the two axes)

    def group_shift(s, every, true):
        """How far the drawn group is moved off its place on the subject, focus points per frame, when the last
        measurement is up to `every` frames old (0x17af570: by the follower's change of point since then)."""
        cell = lambda p: np.array([session.nearest_point(*q) for q in p])
        f, t, old = cell(s.at), cell(true), np.arange(len(s.at)) // every * every
        return np.abs((f - f[old]) - (t - t[old])).max(1)

    @classmethod
    def of(cls, frames, at, lost, starts, start):
        true, at = np.array([(f.x, f.y) for f in frames], float), np.array(at, float)
        rel = at - true
        drift = np.abs(rel - np.subtract(start, true[0])).max(1) / PITCH
        out = (np.abs(rel) > (WIDTH / 2, HEIGHT / 2)).any(1)
        times = np.array([f.time for f in frames])
        far = [np.abs(np.subtract(p, true[np.abs(times - t).argmin()])).max() / PITCH for t, p in starts]
        return cls(drift, out, np.array(lost, bool), [t for t, _ in starts], np.array(far), at, np.abs(rel).max(1) / PITCH)

def run(scene, length=2000, rate=60, point=(6, 3), **kw):
    c, frames, at, lost = clip.camera(point, **kw), [], [], []
    for t in session.frame_times(length, rate):
        f = scene.frame(t)
        r = c.live_frame(f)
        frames.append(f)
        at.append((r.x, r.y))
        lost.append(r.lost)
    return Path.of(frames, at, lost, c.starts, session.point_xy(point))

# --- sweeps ----------------------------------------------------------------------------------------

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'work', 'slip')
SEEDS = 20

@dataclasses.dataclass(frozen=True)
class Case:
    contrast: float = 3
    noise: float = 4
    speed: float = 0            # degrees per second, 0 = only the hand's movement
    rate: int = 60
    defocus: float = 8
    length: int = 700
    luma: float = LUMA
    point: tuple = (6, 3)
    follower: str = 'stock'     # a key of followers()
    first_seed: int = 0
    once: float = 0             # one turn of this many pixels at `speed` instead of to and fro
    gap: float = None
    rack: tuple = None
    tint: float = 0
    hide: tuple = None

    def extra(s):
        return ' '.join(f'{k}={getattr(s, k)}' for k in ('once', 'gap', 'tint', 'rack', 'hide') if getattr(s, k) not in (0, None, False) or k == 'gap' and s.gap is not None) + (
            f' point={s.point}' if s.point != (6, 3) else '')

FIRST, LAST = chase.WORK + 0x16c804, chase.WORK + 0x17c804      # templates: first look, last match
TEMPLATE = 0x4000

class Templates:
    """After every frame, overwrite one of the two templates with the other (as a prototype for session.Camera)."""
    def __init__(s, source, target):
        s.source, s.target = source, target

    def new_frame(s, camera, image):
        pass

    def started(s, camera, chosen):
        pass

    def search(s, camera, deliver):
        camera.uc.mem_write(s.target, bytes(camera.uc.mem_read(s.source, TEMPLATE)))
        deliver()

def followers():
    """Name -> how to build the follower: the prototypes, and one change at a time to find causes."""
    size = lambda n: {'cfg_overrides': {0x165a5: n, 0x165a7: n}}            # pixels of the 640 wide image, factory 32
    return {'stock': lambda: {},
            'movement': lambda: {'prototype': variants.Movement()},
            'check': lambda: {'prototype': variants.TemplateCheck()},
            'both': lambda: {'prototype': variants.Both()},
            'no update': lambda: {'prototype': Templates(FIRST, LAST)},
            'no first look': lambda: {'prototype': Templates(LAST, FIRST)},
            'early stop': lambda: {'cfg_overrides': {0x165ac: 2}},          # rings without improvement, factory 18
            'any colour': lambda: {'cfg_overrides': {0x16604: 255}},      # no test of the mean colour (its limit: 0x165fb = 12)
            'template x2': lambda: size(64), 'template x3': lambda: size(96)}

def one(job):
    case, seed = job
    path = once(case.speed, case.once) if case.once else turn(case.speed) if case.speed else None
    scene = Scene(seed, case.contrast, case.noise, path, case.defocus, subject_luma=case.luma, gap=case.gap, rack=case.rack,
                  tint=case.tint, hide=case.hide)
    return case, seed, run(scene, case.length, case.rate, case.point, **followers()[case.follower]())

def sweep(name, cases, seeds=SEEDS, processes=4):
    """Run every case with every seed; prints one line per case and saves all paths to work/slip/<name>.pickle."""
    import pickle
    from multiprocessing import Pool
    os.makedirs(OUT, exist_ok=True)
    jobs, done = [(c, c.first_seed + k) for c in cases for k in range(seeds)], {}
    print(HEAD, flush=True)
    with Pool(processes) as pool:
        for case, seed, path in pool.imap(one, jobs):
            done.setdefault(case, []).append(path)
            if len(done[case]) == seeds:
                print(line(case, done[case]), flush=True)
                with open(f'{OUT}/{name}.pickle', 'wb') as f:
                    pickle.dump(done, f)
    return done

HEAD = ('contrast noise deg/s rate defocus follower / changes | drift median 90% max | % frames >=1 off, >=1.5, >=2, outside | '
        '% lost, restarts/run, 50 and 90 % of their distance | runs outside, runs ending outside')

def line(case, paths):
    """drift: from the place it started on; off: from the subject's centre; both in focus points."""
    drift, off = np.concatenate([p.drift for p in paths]), np.concatenate([p.off for p in paths])
    out = np.concatenate([p.outside for p in paths])
    far = [d for p in paths for d in p.start_off[1:]]
    far = '%.1f %.1f' % tuple(np.percentile(far, [50, 90])) if far else '-'
    return (f'{case.contrast:4g} {case.noise:4g} {case.speed:4g} {case.rate:3d} {case.defocus:3g} {case.follower:13s} {case.extra():22s} | '
            f'{np.median(drift):4.2f} {np.percentile(drift, 90):4.2f} {drift.max():4.2f} | '
            f'{100 * (off >= 1).mean():4.1f} {100 * (off >= 1.5).mean():4.1f} {100 * (off >= 2).mean():4.1f} '
            f'{100 * out.mean():4.1f} | {100 * np.mean(np.concatenate([p.lost for p in paths])):4.1f} '
            f'{np.mean([len(p.starts) - 1 for p in paths]):4.2f} {far} | {sum(p.outside.any() for p in paths):2d} '
            f'{sum(p.outside[-1] for p in paths):2d} of {len(paths)}')

def against(cases, names):
    return [dataclasses.replace(c, follower=n) for c in cases for n in names]

SWEEPS = {
    # 30 a second from here to 'plain causes': a plain picture is searched in full, which takes half a second a frame
    'similar causes': against([Case(0, 4, 40, 30, gap=12)], ('stock', 'no update', 'no first look', 'early stop',
                                                             'template x2', 'template x3', 'movement', 'check')),
    'tint': [Case(0, 4, 40, 30, gap=12, tint=t) for t in (6, 11, 14)],
    'plain causes': against([Case(3, 10, 40, 30)], ('stock', 'no update', 'no first look', 'early stop', 'template x2')) +
                    against([Case(0, 4, 40, 30), Case(0, 4, 40, 30, gap=12, tint=14)], ('any colour',)),
    'hidden': [Case(8, 4, 200, length=2000, once=d, hide=(150, h)) for d in (45, 95, 140) for h in (400, 1000)],
    'colour': [Case(0, 4, 40, 30, gap=12, tint=14, follower='any colour')],
    'main': [Case(c, n, 40) for c in (0, 3, 8, 25) for n in (1, 4, 10)],
    'speed': [Case(c, 4, v) for c in (0, 3, 8) for v in (0, 70)],
    'similar': [Case(c, 4, 40, gap=g) for c in (0, 3) for g in (0, 6, 12, 25)],
    'rack': [Case(c, 4, 0, rack=(100, 500)) for c in (0, 3, 8, 25)],
    'once': [Case(c, 4, v, length=1300, once=d) for c in (3, 8) for v in (70, 125, 200) for d in (95, 180)],
    'edge': [Case(c, 4, 40, point=p) for c in (0, 3, 8) for p in ((5, 3), (4, 3))],
    'rate': [Case(c, 4, v, r, length=1500) for c in (3, 8) for v in (0, 40, 70) for r in (30, 20)],
}

def shifts(name, every=4):
    """Share of the frames in which the drawn group is off its place by 1 and by 2 points or more, per case."""
    import pickle
    with open(f'{OUT}/{name}.pickle', 'rb') as f:
        done = pickle.load(f)
    for c, paths in done.items():
        move, times, off = turn(c.speed) if c.speed else (lambda t: (0, 0)), session.frame_times(c.length, c.rate), []
        for k, p in enumerate(paths):
            wobble = hand(c.first_seed + k)
            true = [np.add(move(t), wobble(t)) + (320, 240) for t in times]
            off.append(p.group_shift(max(every * c.rate // 60, 1), true))
        off = np.concatenate(off)
        print(f'{c.contrast:4g} {c.noise:4g} {c.speed:4g} {c.rate:3d} {c.follower:13s} | '
              f'{100 * (off >= 1).mean():4.1f} {100 * (off >= 2).mean():4.1f} max {off.max()}')

if __name__ == '__main__':
    if sys.argv[1] == 'shifts':
        shifts(sys.argv[2])
        sys.exit()
    for name in sys.argv[1:]:
        sweep(name, SWEEPS[name])
