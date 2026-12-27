"""Faults of UltraTrack that were repaired: 1:1 pictures, small changes of light, a press on a black frame, movements that
are rounded to one side."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, ultra, worlds

def world(seed=3, kind='hard', at=lambda t: (.6 * t, 0)):
    return worlds.World(seed, kind, at)

def follow(images, times, start, **kw):
    t = anchor.Tracker(start, **kw)
    return t, [t.step(i, k) for i, k in zip(images, times)]

def square(image):
    """As the camera has it at 1:1: black outside columns 107 to 532 (0x1893670)."""
    out = image.copy()
    out[:, :107] = out[:, 533:] = 0
    return out

TIMES = [33 * k for k in range(12)]

def test_the_black_columns_of_1_1_do_not_hold_the_scene():
    w = world(at=lambda t: (.6 * t if t < 200 else 120 - .6 * (t - 200), 0))
    frames = [w.frame(t) for t in TIMES]
    _, out = follow([square(f.image) for f in frames], TIMES, (frames[0].x, frames[0].y), side=anchor.SIDE)
    assert all(r.state == anchor.LOCKED and np.hypot(r.x - f.x, r.y - f.y) < 8 for f, r in zip(frames, out))

def test_nothing_reads_the_black_columns():
    w = world()
    frames, rng = [w.frame(t).image for t in TIMES], np.random.default_rng(1)
    def noisy(a):
        a = a.copy()
        a[:, :104], a[:, 536:] = (rng.integers(0, 256, b.shape) for b in (a[:, :104], a[:, 536:]))
        return a
    f = w.frame(0)
    a, b = (follow(v, TIMES, (f.x, f.y), side=anchor.SIDE)[1] for v in ([square(i) for i in frames], [noisy(i) for i in frames]))
    assert [(r.x, r.y, r.state, r.first) for r in a] == [(r.x, r.y, r.state, r.first) for r in b]

def lit(image, k):
    return np.clip(image * k, 0, 255).astype(np.uint8)

@pytest.mark.parametrize('light', [lambda k: 1 + .02 * (k % 2), lambda k: 1 + .3 * np.sin(k / 45), lambda k: .8 + .2 * np.cos(k / 60)], ids=['flicker', 'brighter first', 'darker first'])
def test_the_light_does_not_drift(light):
    f = world(at=lambda t: (0, 0)).frame(0)
    t = anchor.Tracker((f.x, f.y))
    image = lit(f.image, .7)
    seen = 0
    for k in range(600):
        seen += t.step(lit(image, light(k)), 33 * k).state == anchor.LOCKED
        assert abs(t.light / anchor.ONE / (light(k) / light(0)) - 1) < .06
    assert seen > .8 * 600

@pytest.mark.parametrize('level', [0, 255])
def test_a_press_on_an_empty_frame_waits_for_a_picture(level):
    f = world(at=lambda t: (0, 0)).frame(0)
    empty = np.full_like(f.image, level)
    t, out = follow([empty, empty, empty] + [f.image] * 5, TIMES, (f.x, f.y))
    assert [r.state for r in out[:3]] == [anchor.ANCHORED] * 3 and (out[0].x, out[0].y) == (f.x, f.y)
    assert all(r.state == anchor.LOCKED and np.hypot(r.x - f.x, r.y - f.y) < 4 for r in out[3:])

def test_a_subject_in_the_dark_is_taken_after_a_while():
    t, out = follow([np.zeros((480, 640, 3), np.uint8)] * 40, [50 * k for k in range(40)], (320, 240))
    assert t.first is not None

def test_movements_are_rounded_alike_to_both_sides():
    assert [anchor.nearest(v, 8) for v in (-13, -12, -11, -4, -3, 0, 3, 4, 11, 12, 13)] == [-2, -2, -1, -1, 0, 0, 0, 1, 1, 2, 2]

def test_a_press_late_on_the_clock_is_a_press():
    """Nothing is remembered from a time before the press."""
    w = world(at=lambda t: (.3 * t, 0))
    frames = [w.frame(t) for t in TIMES]
    late = 1 << 30
    a, b = (follow([f.image for f in frames], [t + start for t in TIMES], (frames[0].x, frames[0].y))[1] for start in (0, late))
    assert [(r.x, r.y, r.state) for r in a] == [(r.x, r.y, r.state) for r in b]
