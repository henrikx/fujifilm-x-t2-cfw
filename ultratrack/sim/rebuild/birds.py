"""A bird crossing the sky, followed by hand at 35 mm. MODELLED, not camera images.

frames(seed, kind, span, ...) -> [chase.Frame] at 60 a second; x, y is the body, not the wing tips; visible is False behind a
branch and outside the 3:2 picture. Any follower can run on them (ultratrack/sim/rebuild/bench.py: cases bird:KIND:SPAN).
kind: clear (slight brightness gradient), cloud, blue (a bright bird on blue), trees (they fill the picture behind the bird for
a while), branch (hides it for 0.3 s), side (the bird is moved to one side of the picture while panning), start (it is before trees at
the press and leaves them after a while), tones (dark wings and a light belly, clear sky).
span: wing span in pixels of 640. 17 px a degree at 35 mm: a pigeon (0.65 m) is 127 px at 5 m and 25 at 25 m, a gull
(1.2 m) 234 and 47. Sizes from 100 on fly like a gull (3 beats a second, gliding in between), others like a pigeon (5.5 beats).
ASSUMED: all numbers here; the photographer reacts after 0.12 s; at most 1300 px a second (78 degrees), or no
hand could follow it. The tremor is that of ultratrack/scene/hand.py.
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import chase, hand, pan
from chase import Frame, W, H

PX = 17                                 # per degree at 35 mm
KINDS = 'clear', 'cloud', 'blue', 'trees', 'branch', 'side', 'start', 'tones', 'pair', 'cross'

def tiled(tex, x, y):
    """Bilinear sample of a texture that repeats."""
    h, w = tex.shape[:2]
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - i)[None, :, None], (y - j)[:, None, None]
    a, b, c, d = (tex[np.ix_((j + v) % h, (i + u) % w)] for v, u in ((0, 0), (0, 1), (1, 0), (1, 1)))
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

class Flight:
    """Bird and camera path, integrated in steps of 2 ms."""
    def __init__(s, seed, kind, span, length):
        rng = np.random.default_rng((seed, 21))
        gull = span >= 100
        metres = 1.2 if gull else .65
        away = metres / np.radians(span / PX)
        speed = min(np.degrees(rng.uniform(8, 15) / away) * PX, 1300) / 1000          # px per ms
        n = int(length / 2) + 100
        t = np.arange(n) * 2.
        heading = rng.choice((0, np.pi)) + rng.uniform(-.3, .3) + .35 * np.sin(t / rng.uniform(500, 900) + rng.uniform(0, 6))
        s.sharp = rng.uniform(.55, .7) * length                                     # one sharp turn within 0.25 s
        heading = heading + rng.choice((-1, 1)) * rng.uniform(1., 1.6) * np.clip((t - s.sharp) / 250, 0, 1)
        v = speed * np.stack([np.cos(heading), np.sin(heading)], 1)
        bird = np.cumsum(v, 0) * 2
        late = 60                                                                   # samples: 0.12 s
        cam, off = np.zeros((n, 2)), np.zeros((n, 2))
        off[:, 0] = rng.choice((-1, 1)) * 180 * np.clip((t - 300) / 600, 0, 1) if kind == 'side' else 0
        cam[0], pace = bird[0], v[0].copy()
        for k in range(1, n):
            o = max(k - late, 0)
            wish = v[o] + .005 * (bird[o] + off[o] - cam[o])                        # speed seen a moment ago, and the miss
            pace += (wish - pace) * .02                                             # the arm's own inertia: it overshoots
            cam[k] = cam[k - 1] + pace * 2
        h = hand.Hand(seed, strength=1)
        shake = np.array([h.tremor(x / 1000) for x in t])
        cam += (shake[:, :2] - shake[0, :2]) * PX
        s.t, s.bird, s.cam, s.heading, s.span = t, bird, cam, heading, span
        beats = 3 if gull else 5.5
        phase = 2 * np.pi * beats * t / 1000 + rng.uniform(0, 6)
        flap = np.clip(1.5 * np.sin(t / 420 + rng.uniform(0, 6)) + .7, .08, 1) if gull else 1
        s.wing = np.radians(50) * np.sin(phase) * flap + .1

    def at(s, t):
        f = lambda a: float(np.interp(t, s.t, a))
        return (f(s.bird[:, 0]), f(s.bird[:, 1])), (f(s.cam[:, 0]), f(s.cam[:, 1])), f(s.heading), f(s.wing)

def capsule(x, y, a, b, ra, rb):
    """Coverage 0..1 of a tapering stroke from a to b."""
    d = np.subtract(b, a)
    k = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / max(d @ d, 1e-6), 0, 1)
    return np.clip(ra + (rb - ra) * k - np.hypot(x - a[0] - k * d[0], y - a[1] - k * d[1]) + .5, 0, 1)

def draw(img, at, span, heading, wing, tone, belly=None):
    """The bird seen obliquely from below: body along the heading, wings beating."""
    r = int(span * .62) + 3
    xa, xb, ya, yb = max(int(at[0]) - r, 0), min(int(at[0]) + r, W), max(int(at[1]) - r, 0), min(int(at[1]) + r, H)
    if xa >= xb or ya >= yb:
        return
    y, x = np.mgrid[ya:yb, xa:xb] - np.array([at[1], at[0]])[:, None, None]
    ahead = np.array([np.cos(heading), np.sin(heading)])
    across = np.array([-ahead[1], ahead[0]]) * np.cos(wing) * .85
    up = np.array([0, -1]) * np.sin(wing) * .7
    body = np.maximum(capsule(x, y, -ahead * .2 * span, ahead * .16 * span, .02 * span, .055 * span),
                      capsule(x, y, ahead * .1 * span, ahead * .2 * span, .045 * span, .03 * span))
    wings = np.maximum(*(capsule(x, y, ahead * .04 * span, (k * across + up) * span / 2 - ahead * .06 * span, .075 * span, .015 * span)
                         for k in (-1, 1)))
    part = img[ya:yb, xa:xb]
    for cover, shade in ((wings, 14), (body, 0)):
        colour = np.array(belly if belly and cover is body else (tone[0] + shade, tone[1], tone[2]))
        part += cover[..., None] * (colour + np.where((y > 0)[..., None], (10, 0, 0), (0, 0, 0)) - part)

def frames(seed, kind='clear', span=60, length=1600, rate=60, exposure=4., noise=2.):
    if kind not in KINDS:
        raise ValueError(kind)
    fl, rng = Flight(seed, kind, span, length), np.random.default_rng((seed, 22))
    sky = np.array([110., 160, 100]) if kind == 'blue' else np.array([185., 138, 118])
    tone = (215, 128, 128) if kind == 'blue' else (45, 126, 130)
    soft = pan.noise_texture(rng, 1024, 1024, 256, .5) - 128
    soft = soft * np.minimum(1, np.minimum(*np.meshgrid(*[np.minimum(np.arange(1024), 1023 - np.arange(1024)) / 100] * 2)))     # joins
    leaves = np.stack([pan.noise_texture(rng, 1024, 1024, 16, 1.) * .55 + 15, pan.noise_texture(rng, 1024, 1024, 64, .15) - 10,
                       pan.noise_texture(rng, 1024, 1024, 64, .15) - 8], 2)
    a, b = (fl.at(k * length)[0] for k in ((0, .45) if kind == 'start' else (.3, .5)))
    trees = sorted((a[0], b[0])) if kind in ('trees', 'start') else None
    if kind == 'start':                                                         # a good way behind the bird as well
        trees = [trees[0] - 200 * (a[0] < b[0]), trees[1] + 200 * (a[0] > b[0])]
    start = .35 * length
    branch = [fl.at(start + k)[0] for k in (0, 150, 300)] if kind == 'branch' else None
    reach = np.hypot(*np.subtract(branch[2], branch[0])) / 2 + .1 * span if branch else 0
    pair = np.random.default_rng((seed, 24))                                    # pair: another one flies along, 1.4 to 3.6 wing spans away;
                                                                                # cross: overtakes it at half a span, 5 spans a second
    angle, apart, sways = pair.uniform(0, 2 * np.pi), pair.uniform(2.2, 2.8), pair.uniform(0, 2 * np.pi, 2)
    def other(t):
        if kind == 'cross':
            u, v = 5 * (t / length - apart / 5) * length / 1000, .5
            return span * (u * np.cos(angle) - v * np.sin(angle)), span * (u * np.sin(angle) + v * np.cos(angle))
        away = apart + .8 * np.sin(t / 350 + sways[0])
        turn = angle + .5 * np.sin(t / 600 + sways[1])
        return span * away * np.cos(turn), span * away * np.sin(turn)
    def picture(t):
        bird, cam, heading, wing = fl.at(t)
        x, y = np.arange(W) - W / 2 + cam[0], np.arange(H) - H / 2 + cam[1]
        img = np.broadcast_to(sky, (H, W, 3)).copy()
        img[..., 0] += (y * .02)[:, None].clip(-25, 25) + (np.arange(W) - W / 2) * .01
        if kind == 'cloud':
            img += tiled(soft[..., None], x, y) * (1, -.2, .1)
        if trees:
            edge = 12 * np.sin(y / 23) + 7 * np.sin(y / 7)
            m = np.clip(np.minimum(x[None] - trees[0] - edge[:, None], trees[1] - x[None] + edge[:, None]) / 3, 0, 1)[..., None]
            if m.any():
                img = img * (1 - m) + tiled(leaves, x, y) * m
        at = bird[0] - cam[0] + W / 2, bird[1] - cam[1] + H / 2
        if kind in ('pair', 'cross'):
            draw(img, np.add(at, other(t)), span, heading, -wing + .2, tone)
        draw(img, at, span, heading, wing, tone, (215, 126, 130) if kind == 'tones' else None)
        if branch:
            gx, gy = x[None] - branch[1][0], y[:, None] - branch[1][1]
            m = np.clip((reach + .35 * span + 5 * np.sin(np.arctan2(gy, gx) * 9) - np.hypot(gx, gy)) / 2, 0, 1)[..., None]
            if m.any():
                img = img * (1 - m) + tiled(leaves, x, y) * m
        return img, at, branch and np.hypot(bird[0] - branch[1][0], bird[1] - branch[1][1]) < reach + .25 * span
    out = []
    for t in np.arange(0, length - 1e-6, 1000 / rate):
        _, at, hidden = picture(t)
        p, q = fl.at(max(t - exposure / 2, 0)), fl.at(t + exposure / 2)
        n = min(6, int(np.hypot(*np.subtract(p[1], q[1])) / 3) + 2)
        img = sum(picture(max(u, 0))[0] for u in np.linspace(t - exposure / 2, t + exposure / 2, n)) / n
        img = img + np.random.default_rng((seed, int(t * 1000), 23)).normal(0, noise, img.shape)
        inside = 5 < at[0] < W - 5 and chase.BAND + 5 < at[1] < H - chase.BAND - 5
        out.append(Frame(np.clip(img + .5, 0, 255).astype(np.uint8), int(round(t)), at[0], at[1], max(.5 * span, 16), bool(inside and not hidden)))
    return out
