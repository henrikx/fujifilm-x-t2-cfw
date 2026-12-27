"""Synthetic scenes for the rebuild: ultratrack/sim/pan.py's textures plus a lookalike, something in front, and plain subjects.

Everything moves by functions of time in ms. A frame is an average over the exposure. MODELLED, not camera images.
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import chase, pan
from chase import Frame, W, H

class World:
    """camera(t): offset (x, y) in pixels. subject(t): its place in the image for a camera at (0, 0).
    kind: 'plain' or 'hard' background (pan.Scene). contrast: of the subject's texture. lookalike(t): place of a copy of
    the subject drawn behind it, or None. likeness: 1 = exact copy, 0 = other texture. cover(t): something hides the
    subject and moves with the picture. front(t): place of an unrelated object drawn over the subject, or None.
    flat: background without detail. grow(t): size factor. morph(t): 0..1, how far the subject has turned into another texture.
    roll(t): degrees the camera is turned about its axis."""
    def __init__(s, seed, kind, camera, subject=lambda t: (320, 240), size=80, exposure=8.0, noise=2.0, breathe=.03,
                 contrast=1.0, lookalike=None, likeness=.7, cover=None, front=None, flicker=0.0,
                 flat=False, grow=None, morph=None, roll=None):
        s.seed, s.camera, s.subject, s.size, s.exposure, s.noise, s.breathe = seed, camera, subject, size, exposure, noise, breathe
        s.lookalike, s.cover, s.front, s.flicker = lookalike, cover, front, flicker
        s.grow, s.morph, s.roll = grow or (lambda t: 1.0), morph, roll
        base = pan.Scene(seed, kind, size)
        rng, n = np.random.default_rng((seed, 77)), 2 * size
        cell = max(16 * size // 80, 4)          # small subjects keep the same number of details
        texture = lambda c: np.stack([pan.noise_texture(rng, n, n, 2 * cell if size < 80 else 16, 1.5 * c),
                                      pan.noise_texture(rng, n, n, 64, .25 * c) + 40, pan.noise_texture(rng, n, n, 64, .25 * c) + 40], 2)
        s.bg = base.bg.astype(np.float32)
        if flat:
            s.bg = s.bg.mean((0, 1), keepdims=True) + np.zeros_like(s.bg)
        s.fg = (base.fg if size >= 80 and contrast == 1 else texture(contrast)).astype(np.float32)
        if contrast < 1:                        # a plain object: one tone, unlike the average of what is behind
            s.fg[..., 0] += rng.choice((-1, 1)) * 35
        s.other = (likeness * s.fg + (1 - likeness) * texture(1)).astype(np.float32)
        s.turned = texture(1).astype(np.float32) if morph else None
        s.thing = np.stack([pan.noise_texture(rng, n, n, 24, 1.2), np.full((n, n), 110.), np.full((n, n), 150.)], 2).astype(np.float32)
        s.cache = {}

    def where(s, t):
        return s.tilt(t, *s.level(t))

    def level(s, t):
        """The subject's place in the image before roll."""
        c, p = s.camera(t), s.subject(t)
        return p[0] - c[0], p[1] - c[1]

    def tilt(s, t, x, y, back=1):
        if not s.roll:
            return x, y
        a = np.radians(s.roll(t)) * back
        x, y = x - W / 2, y - H / 2
        return x * np.cos(a) - y * np.sin(a) + W / 2, x * np.sin(a) + y * np.cos(a) + H / 2

    def turned_picture(s, img, t):
        """The picture as the rolled camera sees it, bilinear."""
        xs, ys = s.tilt(t, *np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32)), -1)
        xs, ys = np.clip(xs, 0, W - 1.001), np.clip(ys, 0, H - 1.001)
        i, j = xs.astype(np.int32), ys.astype(np.int32)
        fx, fy = (xs - i)[..., None].astype(np.float32), (ys - j)[..., None].astype(np.float32)
        flat, k = img.reshape(-1, 3), j * W + i
        return (flat[k] * (1 - fx) + flat[k + 1] * fx) * (1 - fy) + (flat[k + W] * (1 - fx) + flat[k + W + 1] * fx) * fy

    def _draw(s, img, tex, at, side):
        x0, y0 = at[0] - side / 2, at[1] - side / 2
        xa, xb = max(int(np.ceil(x0)), 0), min(int(np.ceil(x0 + side)), W)
        ya, yb = max(int(np.ceil(y0)), 0), min(int(np.ceil(y0 + side)), H)
        if xb > xa and yb > ya:
            k = tex.shape[0] / side
            img[ya:yb, xa:xb] = pan.sample(tex, (np.arange(ya, yb) - y0) * k, (np.arange(xa, xb) - x0) * k)

    def _render(s, t):
        cam, scale = s.camera(t), s.grow(t) * (1 + s.breathe * np.sin(t / 132))
        at = lambda p: (p[0] - cam[0], p[1] - cam[1])
        img = pan.sample(s.bg, np.arange(H) + 200 + cam[1], np.arange(W) + pan.Scene.PAD + cam[0]).astype(np.float32)
        if s.lookalike:
            s._draw(img, s.other, at(s.lookalike(t)), s.size)
        s._draw(img, s.fg if not s.morph else s.fg + s.morph(t) * (s.turned - s.fg), s.level(t), s.size * scale)
        if s.cover and s.cover(t):
            s._draw(img, s.thing, s.level(t), s.size * 1.4)
        if s.front and s.front(t):
            s._draw(img, s.thing, at(s.front(t)), s.size * 1.4)
        return s.turned_picture(img, t) if s.roll else img

    def frame(s, t):
        if t in s.cache:
            return s.cache[t]
        a, b = t - s.exposure / 2, t + s.exposure / 2
        smear = max(np.hypot(*np.subtract(f(a), f(b))) for f in (s.camera, s.where))
        n = 1 if smear < .5 else min(8, int(smear / 3) + 2)
        img = sum(s._render(u) for u in ([t] if n == 1 else np.linspace(a, b, n))) / n
        rng = np.random.default_rng((s.seed, int(t * 1000)))
        if s.flicker:
            img = img * (1 + s.flicker * np.sin(t * .9))
        img = img + rng.normal(0, s.noise, img.shape).astype(np.float32)
        x, y = s.where(t)
        size = s.size * (s.grow(t) * (1 + s.breathe * np.sin(t / 132)))
        seen = 0 < x < W and chase.BAND < y < H - chase.BAND and not (s.cover and s.cover(t))
        if s.front and s.front(t):
            f, p = s.front(t), s.subject(t)
            seen = seen and np.hypot(f[0] - p[0], f[1] - p[1]) > .7 * s.size
        f = Frame(np.clip(img + .5, 0, 255).astype(np.uint8), int(round(t)), x, y, size, seen)
        s.cache[t] = f
        return f
