"""The square UltraTrack draws (ultratrack/sim/rebuild/shown.py)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, shown, worlds

def draw(places, scene=None, seen=lambda i: True, dt=33, side=72):
    """places: pixels per frame; scene: how far the picture moved, pixels per frame."""
    s = shown.Square(side)
    return [s.step(1000 + i * dt, round(16 * x), round(16 * y), seen(i), *(round(16 * v) for v in (scene[i] if scene else (0, 0))))
            for i, (x, y) in enumerate(places)]

def test_noise_of_the_place_does_not_shake_it():
    rng = np.random.default_rng(1)
    raw = [(300 + a, 200 + b) for a, b in rng.normal(0, 1, (200, 2))]
    out = draw(raw, dt=16)
    steps = lambda v: np.sqrt(np.mean(np.sum(np.diff(v, axis=0) ** 2, 1)))
    assert steps([(o.x, o.y) for o in out]) < steps(raw) / 3
    assert max(np.hypot(o.x - 300, o.y - 200) for o in out) < 2

def test_it_does_not_trail_in_a_swing():
    """The picture moves 100 pixels a frame, starting and stopping at once; the place is noisy."""
    rng, move = np.random.default_rng(2), [0] * 5 + [-100] * 4 + [0] * 5
    x = 560 + np.cumsum(move)
    out = draw([(v + e, 240) for v, e in zip(x, rng.normal(0, 1, len(x)))], [(m, 0) for m in move])
    assert max(abs(o.x - v) for o, v in zip(out, x)) < 4

def test_a_subject_that_starts_to_run_is_followed_without_the_scene():
    x = [300] * 5 + [300 + 12 * i for i in range(1, 20)]
    out = draw([(v, 240) for v in x])
    assert max(abs(o.x - v) for o, v in zip(out, x)) < 12 and abs(out[-1].x - x[-1]) < 3

def test_it_goes_at_once_to_where_the_subject_is_found_again():
    out = draw([(300, 200)] * 5 + [(400, 220)] * 2)
    assert (out[5].x, out[5].y) == (400, 220)

def test_its_size_stays_and_it_says_when_it_waits():
    out = draw([(300, 200)] * 9, seen=lambda i: i < 5, side=20)
    assert {o.side for o in out} == {shown.SMALLEST} and [o.seen for o in out] == [True] * 5 + [False] * 4

def test_with_a_still_camera_and_subject_it_stands_still():
    w = worlds.World(6, 'hard', lambda t: (0, 0), breathe=0)
    t = anchor.Tracker((w.frame(0).x, w.frame(0).y))
    out = [t.step(w.frame(i * 33).image, i * 33).drawn for i in range(30)]
    assert max(np.hypot(b.x - a.x, b.y - a.y) for a, b in zip(out[3:], out[4:])) < .5

def test_its_size_is_that_of_the_subject_as_far_as_it_is_known():
    assert shown.size(spot=8) == 44 and shown.size(grain=3) == shown.SMALLEST == 24        # 32 pixels; 12 pixels
    assert shown.size() == shown.USUAL == 30              # not known: the camera's own box
    assert shown.size(spot=32) == 179 and shown.Square(1000).side == shown.LARGEST

def test_the_square_on_a_small_subject_is_small():
    import ultra
    for case in ('smallwalk:hard:16', 'small:hard:24', 'bird:clear:16:0.5'):
        assert {r.drawn.side for r in ultra.run(case, 3380)[1]} <= set(range(24, 37))

# drawn ahead: what is drawn is on the screen some 0.13 s after its picture was taken

def swing(speed, dt=33, still=20, moving=20):
    """The camera turns to the right: the subject's places, and the picture's movement per frame; speed in pixels per second."""
    move = [0] * still + [-round(16 * speed * dt / 1000) / 16] * moving + [0] * still
    return 600 + np.cumsum(move), [(m, 0) for m in move], still + moving

def test_in_a_swing_it_is_drawn_ahead_by_the_way_of_70_ms():
    x, move, end = swing(400)
    out = draw([(v, 240) for v in x], move)
    assert all(abs(o.ahead_x - (o.x - .07 * 400)) < 3 and o.ahead_y == o.y for o in out[end - 12:end])
    assert all(abs(o.x - v) < 1 for o, v in zip(out, x))                        # where the subject is stays known

@pytest.mark.parametrize('dt', [16, 33, 50])
def test_after_the_swing_it_is_back_on_the_subject_in_a_tenth_of_a_second(dt):
    x, move, end = swing(400, dt)
    out = draw([(v, 240) for v in x], move, dt=dt)
    assert all((o.ahead_x, o.ahead_y) == (o.x, o.y) for o in out[end + 100 // dt + 1:])
    assert all(o.ahead_x > v - 30 for o, v in zip(out[end:], x[end:]))          # never farther past it than the way of 70 ms

def test_at_rest_and_in_slow_movements_nothing_is_added():
    rng = np.random.default_rng(1)
    for places in rng.normal(0, 1, (300, 2)) + (300, 200), [(300 + i * .5, 200) for i in range(100)]:       # noise; 30 pixels a second
        assert all((o.ahead_x, o.ahead_y) == (o.x, o.y) for o in draw(places, dt=16)[5:])

def test_it_is_never_drawn_far_from_the_subject_and_not_ahead_after_a_jump():
    x, move, end = swing(2500, moving=8)
    out = draw([(v, 240) for v in x], move)
    assert max(abs(o.ahead_x - o.x) for o in out) == 40
    o = draw([(300, 200)] * 5 + [(400, 220)])[-1]                              # found again elsewhere
    assert (o.ahead_x, o.ahead_y) == (400, 220)
