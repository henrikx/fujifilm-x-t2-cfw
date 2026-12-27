"""Prototypes that act around the original search (ultratrack/sim/variants.py)."""
import numpy as np
import pytest
import session, variants
from session import Camera, World, frame_times, point_xy, nearest_point

START = point_xy((6, 3))

def world(cam, subj=None, kind='plain', seed=0, **kw):
    return World(seed, kind, cam, subj or (lambda t: START), **kw)

def run(w, times, prototype, **kw):
    c = Camera(prototype=prototype, **kw)
    return c, [(w.frame(t), c.live_frame(w.frame(t))) for t in times]

def error(out):
    return max(np.hypot(r.x - f.x, r.y - f.y) for f, r in out)

@pytest.mark.parametrize('dx,dy', [(0, 0), (120, 0), (-200, 40), (60, -80)])
def test_movement_estimate(dx, dy):
    w = world(lambda t: (0, 0) if t < 42 else (dx, dy), kind='hard')
    m = variants.Movement()
    a, b = m.shrink(w.frame(0).image), m.shrink(w.frame(100).image)
    x, y = m.estimate(a, b)
    assert abs(x + dx) <= 6 and abs(y + dy) <= 6       # the picture moves against the camera

def test_movement_start_follows_a_step_beyond_the_radius():
    w = world(lambda t: (0, 0) if t < 42 else (200, 0))
    T = frame_times(150)
    assert run(w, T, None)[1][-1][1].lost
    assert error(run(w, T, variants.Movement())[1]) < 10

def test_movement_start_adds_up_while_the_subject_is_lost():
    # two steps of 100; the subject is hidden on the frame between them
    w = world(lambda t: (0, 0) if t < 42 else (100, 0) if t < 58 else (200, 0),
              lambda t: (-500, 0) if 42 < t < 58 else START, seed=1)
    _, out = run(w, frame_times(150), variants.Movement())
    assert out[3][1].lost and error(out[4:]) < 10

def test_template_check_accepts_the_subject():
    w = world(lambda t: (t * .5, 0), kind='hard')
    p = variants.TemplateCheck()
    _, out = run(w, frame_times(300), p)
    assert p.rejected == 0 and not any(r.lost for _, r in out)

LAX = {0x53b9: 0xff, 0x53ba: 0xff}          # the original accepts almost anything

def jump_to_lookalike():
    """The subject leaves; with the limits above the original takes the background instead."""
    return world(lambda t: (0, 0), lambda t: START if t < 42 else (-300, 0), kind='hard')

def test_template_check_turns_a_wrong_match_into_a_loss():
    w, T = jump_to_lookalike(), frame_times(150)
    _, stock = run(w, T, None, cfg_overrides=LAX)
    p = variants.TemplateCheck()
    c, out = run(w, T, p, cfg_overrides=LAX)
    assert not stock[-1][1].lost and p.rejected > 0
    assert out[-1][1].lost and (out[-1][1].x, out[-1][1].y) == (out[1][1].x, out[1][1].y)
    assert nearest_point(*START) == c.focus_point

def test_rejecting_keeps_the_old_template():
    w = world(lambda t: (0, 0), lambda t: START if t < 42 or t > 142 else (-300, 0), kind='hard')
    _, out = run(w, frame_times(250), variants.TemplateCheck(), cfg_overrides=LAX)
    assert not out[-1][1].lost and error(out[-2:]) < 10

def test_both_combine():
    w = world(lambda t: (0, 0) if t < 42 else (200, 0), kind='hard')
    assert error(run(w, frame_times(150), variants.Both())[1][-3:]) < 10
