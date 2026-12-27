#!/usr/bin/env python3
"""Scenes for size_signal.py: a subject is focused in the middle, the camera swings by hand, and the subject rests at the side of the
picture, where it keeps its distance or changes it. UltraTrack runs on them; what lies around its square is kept for size_signal.py.

  size_scenes.py FOLDER FIRST LAST [CASE ...]         seeds FIRST to LAST - 1; JOBS processes

Drawn in three dimensions: a person (head with hair and face, trunk, arms, legs: ellipsoids with a surface that turns with them, shaded) or a
thing (one ellipsoid), before a photographed panorama (photos.py) or a drawn texture. Clothes and things have surfaces from photographs or drawn ones.
35 mm, f/2: the background and the subject are blurred by as much as their distance from the focus says (thin lens). The focus stays at the
distance of the press. Two pictures are missing against real ones: folds that change, and faces that move.

place: no drawn subject, but a detail of the photograph itself (the ones of photos.py); with placenear:K and placefar:K the camera goes to it or
away from it, so all of the picture gets larger or smaller around it.

Cases without a change of distance: still turn arms side nod cover light shadow reaim edge place, and busy: walks to and
fro, turns, moves the arms and the light changes, all at once. With: near:K and far:K, K times half the depth of
field (circle 0.02 mm), so the size becomes 1 + K d / 30.6 m or 1 - K d / 30.6 m times as large.
"""
import multiprocessing, os, sys
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scene')]
import anchor, bench, chase, hand, pan, photos, scene3d, seeds
from session import point_xy
from distance import blurred

DT, W, H, FOCAL = 1000 / 30, 640, 480, photos.FOCAL
HYPER = 30.6                                # m: 35 mm squared / (f/2 * 0.02 mm)
PIXELS = 27.1                               # of 640 per mm on the sensor
STILL = 'still', 'turn', 'arms', 'side', 'nod', 'cover', 'light', 'shadow', 'reaim', 'edge', 'place', 'busy'
MOVES = tuple(f'{w}:{k}' for w in ('near', 'far', 'placenear', 'placefar') for k in (1, 2, 4))
REST = 8000                                 # ms at the side

def disc(focus, d):
    """Diameter of the blur in pixels of 640 of what is d metres away."""
    return HYPER * .02 * abs(1 / focus - 1 / d) * PIXELS

def ease(t, start, length):
    u = np.clip((t - start) / length, 0, 1)
    return float(u * u * (3 - 2 * u))

def surface(rng, colour, contrast, photo=None):
    """128 x 256, goes around: a colour with a pattern, from a photograph or drawn."""
    if photo is not None:
        y, x = rng.integers(photo.shape[0] - 128), rng.integers(photo.shape[1] - 128)
        a = np.asarray(photo[y:y + 128, x:x + 128], np.float32)
        a = np.concatenate([a, a[:, ::-1]], 1)
    else:
        n = pan.noise_texture(rng, 128, 128, int(rng.choice((8, 16, 32))))
        a = np.concatenate([n, n[:, ::-1]], 1)[..., None] * np.ones(3)
    a = a - a.mean((0, 1))
    a = a / max(a.std(), 1) * 45 * contrast
    return np.clip(a + colour, 0, 255).astype(np.float32)

def head(rng):
    skin = np.array(((225, 180, 155), (195, 145, 115), (120, 80, 60))[rng.integers(3)], np.float32)
    hair = np.array(((40, 30, 25), (110, 75, 45), (200, 170, 110), (120, 120, 120))[rng.integers(4)], np.float32)
    v, u = np.mgrid[0:128, 0:256].astype(np.float32)
    v, u = v / 64 - 1, (u - 64) / 128 * 180         # -1 above, degrees from the nose
    u = (u + 180) % 360 - 180
    a = np.ones((128, 256, 3), np.float32) * skin
    for x, y, w, h, tone in ((-25, -.12, 9, .07, .35), (25, -.12, 9, .07, .35), (-25, -.27, 13, .035, .5), (25, -.27, 13, .035, .5), (0, .42, 17, .05, .55), (0, .12, 7, .12, .85)):
        a *= 1 - (1 - tone) * np.exp(-(((u - x) / w) ** 2 + ((v - y) / h) ** 2) ** 2)[..., None]
    n = pan.noise_texture(rng, 128, 256, 4, .25) - 128
    is_hair = (v < -.5) | (np.abs(u) > 75) & (v < rng.uniform(.1, .7))
    return np.clip(np.where(is_hair[..., None], hair + n[..., None], a + n[..., None] / 6), 0, 255)

SUBJECTS = [(name, k) for name, l in {**photos.FIRST, **photos.SECOND, **photos.THIRD}.items() for k in range(len(l))]

class Part:
    """An ellipsoid: middle (m from the person's, y down, z towards the camera), half axes, tilt in the picture, own turn; p: how boxy."""
    def __init__(s, at, axes, texture, p=2, tilt=None, swing=None):
        s.at, s.axes, s.texture, s.p, s.tilt, s.swing = at, axes, texture, p, tilt or (lambda t: 0.), swing

class Scene:
    def __init__(s, case, seed):
        s.case, s.seed = case, seed
        s.rng = rng = np.random.default_rng((seeds.case_seed(case, seed), 88))
        s.kind, _, k = case.partition(':')
        s.d0 = float((1, 2, 4, 8)[seed % 4] * rng.uniform(.85, 1.15))
        s.place = s.kind.startswith('place')
        s.person = bool(rng.random() < .7) or s.kind in ('arms', 'nod', 'busy')
        name, number = SUBJECTS[rng.integers(len(SUBJECTS))]
        s.photo = photos.panorama(name) if s.place else photos.panorama(list(photos.FIRST | photos.SECOND | photos.THIRD)[rng.integers(12)]) if rng.random() < .75 else None
        # the hand's swing, with the subject from about the middle to a point at the side
        side = rng.choice((-1, 1))
        column = 6 + side * (6 if s.kind == 'edge' else int(rng.integers(4, 7)))
        x0, y0 = point_xy((6, 3)); x1, y1 = point_xy((column, int(rng.integers(2, 5))))
        x1 += rng.uniform(-15, 15) + (side * 25 if s.kind == 'edge' else 0)
        degrees = abs(x1 - x0) / 17
        s.hand = hand.Hand(seeds.case_seed(case + 'hand', seed), degrees, float(rng.uniform(60, 250)), float(rng.uniform(.5, 1)))
        s.press = 500.                                                              # ms before the swing
        s.rest = s.press + 1000 * (s.hand.duration + hand.SETTLE)
        s.end = s.rest + REST
        s.go = s.rest + rng.uniform(300, 1500)
        re = [(s.rest + rng.uniform(500, 6000), rng.uniform(300, 900), rng.normal(0, 40), rng.normal(0, 25)) for _ in range(3)] if s.kind == 'reaim' else []
        def angles(t):
            (yaw, pitch, roll), p = s.hand.tremor(t / 1000 - s.press / 1000), s.hand.progress((t - s.press) / 1000)
            x, y = -(x1 - x0) * p, -(y1 - y0) * p
            for a, n, u, v in re:
                x, y = x + u * ease(t, a, n), y + v * ease(t, a, n)
            return x / 17 + yaw, y / 17 + pitch, roll
        s.angles, s.zero = angles, angles(0)
        # the distance
        s.k = float(k or 0)
        s.ratio = 1 + s.k * s.d0 / HYPER * (1 if s.kind.endswith('near') else -1)
        s.ratio = max(s.ratio, .4)
        s.takes = max(float(rng.choice((500, 1000, 2000, 3000))), abs(s.d0 / s.ratio - s.d0) / 3 * 1000)
        breath, sway = rng.uniform(0, 6, 2), rng.uniform(.002, .008)
        walk = lambda t: float(np.clip((t - s.go) / s.takes, 0, 1))
        s.distance = lambda t: s.d0 + (s.d0 / s.ratio - s.d0) * walk(t) + sway * np.sin(t / 700 + breath[0]) + sway * np.sin(t / 290 + breath[1])
        walking = (lambda t: 0 < walk(t) < 1) if s.k else (lambda t: s.kind in ('side', 'busy'))
        # what the subject does besides
        s.lateral = lambda t: 0.
        if s.kind in ('side', 'busy'):                                                        # walks to and fro, 0.3 to 1.2 m/s, within the side
            room = 45 / FOCAL * s.d0
            v = min(rng.uniform(.3, 1.2), 2.5 * room)               # turns round no more often than 0.4 times a second
            s.lateral = lambda t: room * np.sin(max(t - s.rest, 0) / 1000 * v / room) * (1 if side < 0 else -1)
        base = rng.uniform(-40, 40)
        if s.kind in ('turn', 'busy'):
            turns = [(s.rest + 300 + i * 2500 + rng.uniform(0, 1200), rng.uniform(500, 1600), rng.choice((-1, 1)) * rng.uniform(50, 180)) for i in range(3)]
            s.yaw = lambda t: base + sum(a * ease(t, b, n) for b, n, a in turns)
        else:
            s.yaw = lambda t: base + 4 * np.sin(t / 900 + breath[0])
        nod = [(s.rest + 300 + i * 1500 + rng.uniform(0, 700), rng.uniform(250, 600), rng.normal(0, 25)) for i in range(5)] if s.kind == 'nod' else []
        s.nod = lambda t: sum(a * ease(t, b, n) * (1 - ease(t, b + n + 300, n)) for b, n, a in nod)
        s.light = lambda t: 1.
        if s.kind in ('light', 'busy'):
            steps = [(s.rest + 300 + i * 2500 + rng.uniform(0, 1200), rng.choice((30, 300, 1500)), rng.uniform(.6, 1.6)) for i in range(3)]
            s.light = lambda t: float(np.prod([g ** (ease(t, b, n) * (1 if i % 2 else (1 - ease(t, b + 2000, n)))) for i, (b, n, g) in enumerate(steps)]))
        s.dark = rng.uniform(.4, .75); s.shade_at, s.shade_v = s.rest + rng.uniform(300, 2500), rng.uniform(40, 300) * rng.choice((-1, 1))
        s.cover_at, s.cover_v, s.cover_most = s.rest + rng.uniform(300, 2000), rng.uniform(60, 400), rng.uniform(.25, .8)
        # surfaces
        flat = lambda contrast: surface(rng, rng.uniform(40, 215, 3).mean() * .6 + rng.uniform(40, 215, 3) * .4, contrast, s.photo[1500:2600] if s.photo is not None else None)
        if s.person:
            top, legs = flat(rng.uniform(.15, 1)), flat(rng.uniform(.1, .5))
            f, wild = rng.uniform(1.2, 2.4), s.kind in ('arms', 'busy')
            q = rng.uniform(0, 6, 4)
            gait = lambda t, sign: 28 * np.sin(2 * np.pi * .95 * t / 1000) * sign if walking(t) else 3 * np.sin(t / 800 + q[0])
            arm = lambda sign, i: ((lambda t: sign * (12 + (55 + 50 * np.sin(f * t / 1000 * (1 + .3 * i) + q[i])) * ease(t, s.rest + 300, 500))) if wild else
                                   (lambda t: sign * 8 + .35 * gait(t, 1)))
            s.parts = [Part((-.09, 1.02, 0), (.075, .42, .08), legs, 4, tilt=lambda t: .4 * gait(t, 1)), Part((.09, 1.02, 0), (.075, .42, .08), legs, 4, tilt=lambda t: -.4 * gait(t, 1)),
                       Part((0, .42, 0), (.205, .31, .12), top, 5),
                       Part((-.22, .16, .02), (.05, .33, .05), top, 5, tilt=arm(1, 1), swing=.31), Part((.22, .16, .02), (.05, .33, .05), top, 5, tilt=arm(-1, 2), swing=.31),
                       Part((0, 0, .02), (.078, .118, .098), head(rng), 2.4, tilt=s.nod)]
            s.aim = (0, 0.) if rng.random() < .6 else (0, .35)
        else:
            a = rng.uniform(.08, .35) * (1 if s.d0 > 1.5 else .5)
            s.parts = [Part((0, 0, 0), (a, a * rng.uniform(.6, 1.6), a * rng.uniform(.5, 1.2)), flat(rng.uniform(.4, 1.3)), rng.uniform(2, 6))]
            s.aim = 0, 0.
        if s.place:
            size = max({**photos.FIRST, **photos.SECOND, **photos.THIRD}[name][number][2], photos.LEAST) * 17 / 22.8
            s.parts, s.aim = [Part((0, 0, 0), (size / 2 / FOCAL * s.d0,) * 3, None)], (0, 0.)
        s.cover_surface = flat(.8)
        s.sun = rng.uniform(-1, 1), rng.uniform(-1, 0), rng.uniform(.6, 1.2)
        # the background, blurred once
        s.far = float(s.d0 * rng.uniform(1.3, 6))
        if s.photo is not None:
            u, v = {**photos.FIRST, **photos.SECOND, **photos.THIRD}[name][number][:2] if s.place else (rng.integers(8192), 2048 + rng.integers(-150, 200))
            rows = slice(v - 520, v + 520)
            s.back = np.asarray(s.photo[rows].take(np.arange(u - 1100, u + 1100) % 8192, 1), np.float32)
            s.per = 8192 / 360
        else:
            hard = rng.random() < .5
            s.back = np.stack([pan.noise_texture(rng, 1040, 2200, 16 if hard else 48, 1.5 if hard else .6)] +
                              [pan.noise_texture(rng, 1040, 2200, 64, .25) + (40 if hard else -10) for _ in range(2)], 2).astype(np.float32)
            s.per = 22.8
        s.back = blurred(s.back, max(disc(s.d0, s.far) / 4 * s.per / 17, .3)) if not s.place else s.back

    def matrix(s, t):
        a, b, c = np.subtract(s.angles(t), s.zero)
        return photos.turned(*np.radians((a, b, c)))

    def project(s, m, x, y, z):
        """Metres from the camera, as at t = 0, into the picture."""
        x, y, z = m.T @ (x, y, z)
        return (x / z * FOCAL + W / 2, y / z * FOCAL + H / 2) if z > 0 else (-1e4, -1e4)

    def where(s, t):
        d = s.distance(t)
        return s.project(s.matrix(t), s.lateral(t), 0., d)

    def _paste(s, img, part, t, at, scale, stretch, lean, blur):
        """scale: pixels a metre; stretch: how much wider the edge of the picture shows it; lean: degrees that the camera is rolled."""
        a, b, c = part.axes
        psi = np.radians(s.yaw(t))
        wide = np.hypot(a * np.cos(psi), c * np.sin(psi))
        tilt = np.radians(part.tilt(t) - lean)
        X, Y, Z = part.at
        x, y = X * np.cos(psi) + Z * np.sin(psi), Y - s.aim[1]
        if part.swing:                      # hangs from its upper end
            x, y = x - part.swing * np.sin(tilt), y + part.swing * np.cos(tilt)
        l = np.radians(-lean)
        x, y = x * np.cos(l) - y * np.sin(l), x * np.sin(l) + y * np.cos(l)
        cx, cy = at[0] + x * scale * stretch[0], at[1] + y * scale * stretch[1]
        pad = int(3 * blur) + 2
        rx = (wide * abs(np.cos(tilt)) + b * abs(np.sin(tilt))) * scale * stretch[0] + pad
        ry = (wide * abs(np.sin(tilt)) + b * abs(np.cos(tilt))) * scale * stretch[1] + pad
        x0, x1, y0, y1 = max(int(cx - rx), -pad), min(int(cx + rx) + 2, W + pad), max(int(cy - ry), -pad), min(int(cy + ry) + 2, H + pad)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        gx, gy = np.meshgrid((np.arange(x0, x1) - cx) / scale / stretch[0], (np.arange(y0, y1) - cy) / scale / stretch[1])
        u, v = gx * np.cos(tilt) + gy * np.sin(tilt), -gx * np.sin(tilt) + gy * np.cos(tilt)
        n = 1 - np.minimum(np.abs(v / b), 1) ** part.p
        half = wide * np.sqrt(n) + 1e-6
        alpha = np.clip((half - np.abs(u)) * scale + .5, 0, 1) * np.clip((b - np.abs(v)) * scale + .5, 0, 1)
        q = np.clip(u / half, -1, 1)
        theta = np.arctan2(c * np.sin(psi), a * np.cos(psi)) + np.pi / 2 - np.arcsin(q)            # nose at 90 degrees: column 64
        tu, tv = (theta / (2 * np.pi) * 256) % 256, np.clip((v / b + 1) * 64, 0, 126.9)
        i, j = tu.astype(int), tv.astype(int)
        e, f, tex = (tu - i)[..., None], (tv - j)[..., None], part.texture
        i, k = i % 256, (i + 1) % 256
        col = (tex[j, i] * (1 - e) + tex[j, k] * e) * (1 - f) + (tex[j + 1, i] * (1 - e) + tex[j + 1, k] * e) * f
        up = np.sqrt(np.maximum(1 - q * q, 0))
        lit = (s.sun[0] * q + s.sun[1] * v / b * .6 + s.sun[2] * up) / np.sqrt(sum(w * w for w in s.sun))
        rgba = np.concatenate([col * (.55 + .5 * np.maximum(lit, 0))[..., None], np.ones_like(col[..., :1])], 2) * alpha[..., None]
        if blur > .2:
            rgba = blurred(rgba, blur)
        xa, xb, ya, yb = max(x0, 0), min(x1, W), max(y0, 0), min(y1, H)
        if xa >= xb or ya >= yb:
            return
        rgba = rgba[ya - y0:yb - y0, xa - x0:xb - x0]
        img[ya:yb, xa:xb] = img[ya:yb, xa:xb] * (1 - rgba[..., 3:]) + rgba[..., :3]

    def render(s, t):
        m = s.matrix(t)
        x, y = np.meshgrid((np.arange(W, dtype=np.float32) - W / 2) / FOCAL, (np.arange(H, dtype=np.float32) - H / 2) / FOCAL)
        r = np.stack([x, y, np.ones_like(x)], -1) @ m.T.astype(np.float32)
        u = np.arctan2(r[..., 0], r[..., 2]) * (180 / np.pi * s.per) + 1100
        v = np.arctan2(r[..., 1], np.hypot(r[..., 0], r[..., 2])) * (180 / np.pi * s.per) + 520
        if s.place:
            zoom = s.d0 / s.distance(t)
            u, v = 1100 + (u - 1100) / zoom, 520 + (v - 520) / zoom
        u, v = np.clip(u, 0, 2198), np.clip(v, 0, 1038)
        i, j = u.astype(np.int32), v.astype(np.int32)
        a, b, k, flat = (u - i)[..., None], (v - j)[..., None], j * 2200 + i, s.back.reshape(-1, 3)
        img = (flat[k] * (1 - a) + flat[k + 1] * a) * (1 - b) + (flat[k + 2200] * (1 - a) + flat[k + 2201] * a) * b
        d = s.distance(t)
        at = s.where(t)
        off = np.arctan((at[0] - W / 2) / FOCAL)
        stretch, lean = (1 / np.cos(off) ** 2, 1 / np.cos(off)), s.angles(t)[2] - s.zero[2]
        blur = disc(s.d0, d) / 4
        if s.place and blur > .2:
            img = blurred(img, blur)
        for part in s.parts if not s.place else ():
            s._paste(img, part, t, at, FOCAL / d, stretch, lean, blur)
        X, Y = x * FOCAL + W / 2, y * FOCAL + H / 2
        if s.kind == 'shadow' and t > s.shade_at - 1000:                # the edge of a shadow goes over it, and back later
            go = (t - s.shade_at) / 1000 * s.shade_v
            edge = at[0] - 60 * np.sign(s.shade_v) + go
            img *= (s.dark + (1 - s.dark) * np.clip((X - edge) * np.sign(s.shade_v) / 12 + .5, 0, 1))[..., None]
        if s.kind == 'cover' and t > s.cover_at - 2000:                 # something nearer comes in from below or the side, stays for 1.5 s and goes
            size = 2 * s.parts[-1].axes[0] * FOCAL / s.d0
            come = min(max((t - s.cover_at) / 1000 * s.cover_v, 0), s.cover_most * size + 40)
            gone = max((t - s.cover_at - 1000 * (s.cover_most * size + 40) / s.cover_v - 1500) / 1000 * s.cover_v, 0)
            sign = 1 if s.seed % 2 else -1
            edge = at[0] - sign * (size / 2 + 40) + sign * (come - gone)
            alpha = np.clip((edge - X) * sign / 6 + .5, 0, 1)[..., None]
            tex = s.cover_surface[(Y.astype(int) // 2) % 128, ((X - edge).astype(int) // 2) % 256]
            img = img * (1 - alpha) + tex * alpha
        return img * s.light(t)

    def frame(s, t, exposure=8.):
        a, b = s.where(t - exposure / 2), s.where(t + exposure / 2)
        smear = np.hypot(*np.subtract(a, b))
        n = 1 if smear < 1 else min(6, int(smear / 3) + 2)
        img = sum(s.render(u) for u in ([t] if n == 1 else np.linspace(t - exposure / 2, t + exposure / 2, n))) / n
        img = img + np.random.default_rng((s.seed, int(t * 1000))).normal(0, 2, img.shape)
        out = scene3d.ycc(np.clip(img, 0, 255).astype(np.float32))
        out[:chase.BAND] = out[H - chase.BAND:] = 0, 128, 128
        return out

FINE, COARSE = 112, 64                      # samples kept of the 320 and the 160 wide picture: 224 and 256 pixels

def run(a):
    folder, case, seed = a
    name = os.path.join(folder, f'{case.replace(":", "")}-{seed}.npz')
    if os.path.exists(name):
        return name
    s, tracker, rows, fine, coarse = Scene(case, seed), None, [], [], []
    for t in np.arange(0, s.end, DT):
        pyramid = anchor.Pyramid(s.frame(t))
        x, y = s.where(t)
        if tracker is None:
            rng = np.random.default_rng((seed, 9))
            w = s.parts[-1].axes[0] * FOCAL / s.d0 * .4         # the focus point is not exactly on the middle
            tracker = anchor.Tracker((int(round(x + rng.uniform(-w, w))), int(round(y + rng.uniform(-w, w)))))
        r = tracker.step(pyramid, int(round(t)))
        if t >= s.rest - 1500:
            for out, w, n in ((fine, 320, FINE), (coarse, 160, COARSE)):
                out.append(anchor.cut(pyramid.level[w], w, n, tracker.px, tracker.py, pyramid.rows[w], pyramid.cols[w]).astype(np.uint8))
            rows.append((t, tracker.px, tracker.py, r.state, *tracker.shift, tracker.vx, tracker.vy, r.first, r.recent, tracker.light, x, y, s.distance(t),
                         tracker.blob.r, tracker.tones.r))
    d = [s.distance(0), *np.array(rows)[:, 13]]
    np.savez(name, rows=np.array(rows), fine=np.array(fine), coarse=np.array(coarse), d0=s.d0, rest=s.rest, go=s.go, takes=s.takes, ratio=s.ratio,
             person=s.person, photo=s.photo is not None, size=2 * s.parts[-1].axes[0] * FOCAL / s.d0, aim=s.aim[1])
    return name

def main():
    folder, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(folder, exist_ok=True)
    with multiprocessing.Pool(int(os.environ.get('JOBS', 5))) as pool:
        for i, _ in enumerate(pool.imap_unordered(run, [(folder, c, n) for n in range(first, last) for c in sys.argv[4:] or STILL + MOVES], 1)):
            print(i, end=' ', flush=True)

if __name__ == '__main__':
    main()
