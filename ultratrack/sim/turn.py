"""Frames of a fast turn, made from one wide still instead of rendering each of them.

A camera that only rotates about its centre sees no parallax, so every frame is an exact reprojection of one still
taken from that point (ultratrack/scene/recompose.py, still_view and render_still). Speed, frame rate, exposure, direction and
phase then cost no rendering. The motion blur is an average of reprojections over the exposure, in linear light.

The hand's rotation (shake: tremor, uneven turn, roll) is included. Not covered: translation of the camera (hand must be 0), rolling shutter, and focus that turns with the camera: the
defocus is that of the start position, which is off by a fraction of a pixel for the subject.
"""
import os, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scene'))
import recompose as rc

MIN_SAMPLES = 32        # reprojections per frame, spread over the pixel and the exposure; more when the blur is longer

def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, 12.92 * a, 1.055 * a ** (1 / 2.4) - 0.055)

def covered(p, t):
    """Whether the wide still holds the whole picture at time t."""
    syaw, spitch, w, h = rc.still_view(p)
    f, rows = rc.focal_px(p.focal), rc.PICTURE if p.scene == 'outdoor' else rc.H
    _, yaw, pitch = rc.pose(p, t)
    m = np.array(rc.axes(syaw, spitch)) @ np.array(rc.axes(yaw, pitch, rc.roll(p, t))).T
    a, b, c = m @ [[x * rc.W / 2 / f for x in (-1, 1, -1, 1)], [y * rows / 2 / f for y in (-1, -1, 1, 1)], [1] * 4]
    k = f * rc.OVERSAMPLE
    return bool((k * abs(a / c) <= w / 2).all() and (k * abs(b / c) <= h / 2).all())

def make(p, still):
    """(N x 480 x 640 x 3 uint8 sRGB, N x 480 x 640 float32 depth in metres as scene3d.load_depth) of p's sequence."""
    if p.hand or p.reach or p.rolling or p.mask:
        raise ValueError('a turn from a still has no camera translation, rolling shutter or masks; use a full render')
    syaw, spitch, w, h = rc.still_view(p)
    if still['depth'].shape != (h, w):
        raise ValueError(f'the still is {still["depth"].shape}, expected {(h, w)}')
    if p.shake and not all(covered(p, rc.frame_time(p, i + k)) for i in range(rc.n_frames(p)) for k in (-.5, 0, .5)):
        raise ValueError(f'hand movement {p.seed} leaves the still: use less shake or a larger MARGIN')
    rgb, z = still['rgb'].astype(np.float32).reshape(-1, 3), still['depth'].ravel()
    base = np.array(rc.axes(syaw, spitch))
    f, fs = rc.focal_px(p.focal), rc.focal_px(p.focal) * rc.OVERSAMPLE
    rows = rc.PICTURE if p.scene == 'outdoor' else rc.H
    px, py = np.meshgrid(np.arange(rc.W, dtype=np.float32), np.arange(rows, dtype=np.float32))

    def look(t, dx, dy):
        """Still coordinates (pixels) and still depth per unit of frame depth, for each pixel plus (dx, dy)."""
        _, yaw, pitch = rc.pose(p, t)
        m = (base @ np.array(rc.axes(yaw, pitch, rc.roll(p, t))).T).astype(np.float32)
        x, y = (px + dx - rc.W / 2) / f, (rows / 2 - py - dy) / f
        a, b, c = (m[k, 0] * x + m[k, 1] * y + m[k, 2] for k in range(3))
        return w / 2 + fs * a / c, h / 2 - fs * b / c, c

    def nearest(u, v):
        return np.clip(v, 0, h - 1).astype(np.int32) * w + np.clip(u, 0, w - 1).astype(np.int32)

    def frame(i):
        t = rc.frame_time(p, i)
        (_, y0, p0), (_, y1, p1) = (rc.pose(p, t + s * p.exposure / 2) for s in (-1, 1))
        n = max(MIN_SAMPLES, int(np.ceil(6 * f * np.hypot(y1 - y0, p1 - p0))))
        k = np.arange(n)
        spread = np.stack([(0.5 + 0.7549 * k) % 1, (0.5 + 0.5698 * k) % 1], 1)      # even over the pixel ...
        spread += 0.5 - spread.mean(0)                                              # ... and centred on it
        total = np.zeros((rows, rc.W, 3), np.float32)
        for j in range(n):
            u, v, _ = look(t + ((j + 0.5) / n - 0.5) * p.exposure, *spread[j].astype(np.float32))
            total += rgb.take(nearest(u, v), axis=0)
        img = np.rint(srgb(total / n) * 255).astype(np.uint8)
        u, v, c = look(t, 0.5, 0.5)
        d = (z[nearest(u, v)] / c).astype(np.float32)
        return (rc.letterbox(img), rc.letterbox(d, np.nan)) if rows != rc.H else (img, d)

    with ThreadPoolExecutor(8) as pool:
        images, depths = zip(*pool.map(frame, range(rc.n_frames(p))))
    return np.array(images), np.array(depths)
