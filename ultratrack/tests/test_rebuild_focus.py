"""The rebuilt distance estimate and lens decision (ultratrack/sim/rebuild/focus.py)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import focus
from focus import DEPTH

HERE = (6, 3)
def points(subject, back=1000, wide=1, bad=()):
    """All 91 points: `subject` within `wide` of HERE, background elsewhere."""
    return {(c, r): ((2, 0) if (c, r) in bad else (0, int(subject if max(abs(c - 6), abs(r - 3)) <= wide else back)))
            for c in range(13) for r in range(7)}

def run(f, n, make, seen=True, start=0):
    return [f.step(start + i * 33, make(i), HERE, seen) for i in range(n)]

def test_still_subject_moves_the_lens_once():
    rng, f = np.random.default_rng(0), focus.Focus()
    out = run(f, 200, lambda i: points(2000 + rng.normal(0, DEPTH / 2)))
    assert sum(a.lens != b.lens for a, b in zip(out[5:], out[6:])) <= 2
    assert abs(out[-1].lens - 2000) <= DEPTH

def test_holds_without_a_reading_on_the_subject():
    f = focus.Focus()
    run(f, 20, lambda i: points(2000))
    bad = [(c, r) for c in range(5, 8) for r in range(2, 5)]
    out = run(f, 40, lambda i: points(2000, bad=bad), start=660)
    assert all(abs(o.distance - 2000) <= DEPTH and not o.valid for o in out)

def test_holds_while_the_tracker_does_not_see_the_subject():
    f = focus.Focus()
    run(f, 20, lambda i: points(2000))
    out = run(f, 60, lambda i: points(3000, 3000), seen=False, start=660)
    assert all(abs(o.lens - 2000) <= DEPTH for o in out)

def test_follows_an_approach():
    f = focus.Focus()
    true = lambda i: 2000 + 30 * DEPTH * max(i - 20, 0) / 30         # 30 depths of field per second
    out = run(f, 80, lambda i: points(true(i)))
    assert abs(out[-1].lens - true(79)) <= 2 * DEPTH

def test_accepts_a_lasting_change_seen_on_the_subject():
    f = focus.Focus()
    run(f, 20, lambda i: points(1000))
    out = run(f, 40, lambda i: points(2000), start=660)
    assert abs(out[0].distance - 1000) <= DEPTH and abs(out[-1].distance - 2000) <= DEPTH

def test_integers():
    f = focus.Focus()
    run(f, 5, lambda i: points(2000))
    assert all(isinstance(v, int) for v in (f.main.x, f.main.v, f.lens))

def test_learns_nothing_while_the_subject_is_not_seen():
    """Its first distance could be the background's."""
    f = focus.Focus()
    assert all(o is None for o in run(f, 10, lambda i: points(1000, 1000), seen=False))
    assert run(f, 1, lambda i: points(2000), start=330)[0].distance == 2000

def test_two_readings_far_apart_in_time_are_not_a_lasting_change():
    """One now and one a second later were believed, whatever was in between."""
    f = focus.Focus()
    run(f, 20, lambda i: points(2000))
    none = [(c, r) for c in range(5, 8) for r in range(2, 5)]
    out = run(f, 60, lambda i: points(3000, 1000) if i in (0, 30) else points(2000, bad=none), start=660)
    assert all(abs(o.distance - 2000) <= DEPTH for o in out)

def test_the_edge_of_the_subject_is_not_believed_at_once_but_something_nearer_is():
    for other, ms in ((1000, 330), (3000, 0)):
        f = focus.Focus()
        run(f, 20, lambda i: points(2000))
        out = run(f, 20, lambda i: points(other), start=660)
        at = next(i for i, o in enumerate(out) if abs(o.distance - other) <= DEPTH) * 33
        assert ms <= at <= ms + 150

def test_goes_on_by_the_trend_while_there_is_no_reading_and_stops_with_the_subject():
    f = focus.Focus()
    true = lambda i: 2000 + 40 * DEPTH * i / 30
    run(f, 30, lambda i: points(true(i)))
    none = [(c, r) for c in range(5, 8) for r in range(2, 5)]
    out = run(f, 5, lambda i: points(0, bad=none), start=990)
    assert abs(out[-1].lens - true(34)) <= 3 * DEPTH
    out = run(f, 20, lambda i: points(true(34)), start=1155)
    assert abs(out[-1].lens - true(34)) <= DEPTH

def test_nothing_is_read_beside_the_outermost_points():
    f = focus.Focus()
    run(f, 5, lambda i: points(2000))
    x, y = focus.point_xy(HERE)
    assert not f.step(200, points(2050), HERE, True, (x + 40, y)).valid
    assert f.step(233, points(2050), HERE, True, (x + 10, y)).valid

def goes_to(new, step, right=1., missing=0., first=2000, seed=0, ms=4000):
    """When the lens is at a new distance for good, ms after it is there (None: never). right: share of the readings that show it, the others the old one."""
    rng, f, out = np.random.default_rng(seed), focus.Focus(), []
    for i in range(int((1000 + ms) / step)):
        t = i * step
        z = new if t >= 1000 and rng.random() < right else first
        out.append((t, f.step(int(t), points(z + rng.normal(0, DEPTH / 4), bad=[(c, r) for c in range(13) for r in range(7)] if rng.random() < missing else ()), HERE)))
    wrong = [t for t, o in out if o is None or abs(o.distance - new) > 2 * DEPTH]
    return None if wrong[-1] > 800 + ms else max(wrong[-1] + step - 1000, 0)

def test_a_new_distance_is_taken_at_any_frame_rate():
    """Never at 7.5 frames/s, and late with missing readings."""
    for step, missing in ((134, 0), (134, .2), (100, .2), (33.3, .2), (16.7, .2)):
        for new, most in ((2000 + 12 * DEPTH, 700), (2000 - 12 * DEPTH, 1100)):
            took = [goes_to(new, step, missing=missing, seed=k) for k in range(20)]
            assert None not in took and np.percentile(took, 90) <= most, (step, missing, new, took)

def test_a_first_distance_that_was_too_near_is_corrected():
    """The subject's point gives the true distance four times out of five: it was right for 15 % of the time."""
    good = []
    for seed in range(20):
        rng, f = np.random.default_rng(seed), focus.Focus()
        out = [f.step(i * 33, points(2000 + 12 * DEPTH if i < 3 or rng.random() < .2 else 2000), HERE) for i in range(150)]
        good.append(np.mean([abs(o.lens - 2000) <= 3 * DEPTH for o in out]))
    assert np.mean(good) > .65

def test_the_background_now_and_then_is_not_believed():
    """At the edge of the subject up to half the readings are of what is behind it."""
    f, rng = focus.Focus(), np.random.default_rng(3)
    out = [f.step(i * 33, points(2000 if i < 10 or rng.random() < .55 else 1000, wide=0), HERE) for i in range(150)]
    assert np.mean([abs(o.distance - 2000) > 3 * DEPTH for o in out]) < .1
