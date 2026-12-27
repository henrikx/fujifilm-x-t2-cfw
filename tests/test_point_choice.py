"""The original choice of the focus point (0x18b14d4 inside 0x18b8918), set up as at half press in Wide/Tracking."""
import numpy as np
import pytest
import point_choice as pc
from point_choice import Choice

FLAT = {p: (0, 2000) for p in pc.POINTS}

def run(points, follower, n=6, **kw):
    c = Choice(**kw)
    return [c.step(1000 + 33 * i, points, follower) for i in range(n)][-1], c

@pytest.mark.parametrize('point', [(6, 3), (4, 2), (9, 4), (2, 3)])
def test_all_points_valid_stays_on_the_follower(point):
    r, _ = run(FLAT, point)
    assert (r.point, r.ok, r.valid) == (point, 1, True)

def test_index_maps_to_the_grid():
    # only one point is valid: whichever it is, it is chosen, and the index is row by row in the 5x5 window
    for col, row in ((4, 1), (8, 1), (6, 3), (5, 4), (8, 5)):
        pts = {p: (0 if p == (col, row) else 2, 2000) for p in pc.POINTS}
        r, _ = run(pts, (6, 3), 3)
        assert (r.point, r.index) == ((col, row), (row - 1) * 5 + col - 4)

def test_weights_are_the_third_set():
    _, c = run(FLAT, (6, 3))
    w = c.weights()
    assert (w['follower'], w['near follower'], w['nearest of group']) == (85, 48, 0)
    assert w['distance'] == [48, 39, 28, 25, 18, 15]
    assert (w['near cluster'], w['cluster 2'], w['cluster 3']) == (10, 15, 20)

def test_python_score_explains_every_choice():
    rng, c, seen = np.random.default_rng(1), Choice(), set()
    for i in range(300):
        pts = {p: (2 if rng.random() < 0.5 else 0, int(2000 - 300 * (rng.random() < 0.4) + rng.normal(0, 40)))
               for p in pc.POINTS}
        r = c.step(1000 + 33 * i, pts, (int(rng.integers(3, 9)), 3), lost=bool(rng.random() < 0.2))
        if i:
            scores = c.scores()
            assert max(scores, key=lambda k: sum(scores[k].values())) == r.index or \
                sum(scores[r.index].values()) == max(sum(v.values()) for v in scores.values())
            seen |= set(scores[r.index])
    assert {'follower', 'distance', 'cluster 3', 'near cluster'} <= seen

def test_no_valid_point_reports_the_follower_and_the_boxes_go_after_two_records():
    c = Choice()
    for i in range(5):
        c.step(1000 + 33 * i, FLAT, (6, 3))
    none = {p: (2, 0) for p in pc.POINTS}
    out = [c.step(1165 + 33 * i, none, (6, 3)) for i in range(4)]
    assert {r.point for r in out} == {(6, 3)}
    assert [bool(r.boxes) for r in out] == [True, True, False, False]

def test_boxes_are_the_points_at_the_same_distance():
    pts = {p: (0, 2000 if p[0] == 6 else 1000) for p in pc.POINTS}
    r, _ = run(pts, (6, 3))
    assert r.boxes == ((6, 2), (6, 3), (6, 4))

def test_depth_of_field_comes_from_the_cameras_own_formula():
    e = Choice().e
    assert [e.call(0xd1c268, a, 0) for a in (6, 9)] == [200, 283]              # aperture index -> f-number x 100
    assert abs(e.call(0xd1e4a4, 0, 6, 100) - pc.DEPTH) <= 1                 # f/2
    assert abs(e.call(0xd1e4a4, 0, 9, 100) / pc.DEPTH - 1.41) < .03

def test_the_group_takes_points_within_one_depth():
    pts = dict(FLAT)
    for dx, off in ((-1, .4), (1, .9), (0, 1.3)):
        for dy in (-1, 1) if dx == 0 else (0,):
            pts[(6 + dx, 3 + dy)] = (0, int(2000 + off * pc.DEPTH))
    pts.update({(c, r): (0, 1000) for c in (5, 7) for r in (2, 4)})
    r, _ = run(pts, (6, 3))
    assert r.boxes == ((5, 3), (6, 3), (7, 3))

def test_a_new_group_is_drawn_only_after_it_was_chosen_for_a_while():
    c, side = Choice(), {p: (0 if p == (8, 3) else 2, 2000) for p in pc.POINTS}
    for i in range(20):
        c.step(1000 + 33 * i, FLAT, (6, 3))
    out = [c.step(1660 + 33 * i, side, (6, 3)) for i in range(12)]
    assert {r.point for r in out} == {(8, 3)}
    first = [(8, 3) in r.boxes for r in out].index(True)
    assert 3 <= first <= 6 and out[-1].boxes == ((8, 3),)

def test_distance_prediction_pulls_to_the_last_distance():
    # the follower's point has nothing; two single points do, the one at the old distance is further away
    c, pts = Choice(), {p: (2, 0) for p in pc.POINTS}
    for i in range(12):
        c.step(1000 + 33 * i, FLAT, (6, 3))
    pts[(8, 4)], pts[(7, 3)] = (0, 2000), (0, 1400)
    assert c.step(1396, pts, (6, 3)).point == (8, 4)
    s = c.scores()
    assert s[19]['distance'] >= 20 and s[13]['distance'] == 0

# --- a plain subject ---------------------------------------------------------------------------------------
import cup, prevent

def test_cup_layout():
    s = cup.Scene(width=3.5, height=3.5, center=(6, 3), separation=15)
    assert s.cover((6, 3)) == 1 and s.cover((8, 3)) == pytest.approx(0.25) and s.cover((9, 3)) == 0
    m = s.measure(0, np.random.default_rng(0))
    assert m[(6, 3)][0] == 0 and abs(m[(6, 3)][1] - cup.NEAR) < 200
    assert abs(m[(10, 3)][1] - (cup.NEAR - 15 * cup.DEPTH)) < 200

def test_invalid_share_and_its_duration():
    gaps = cup.Gaps(0.3, 5, np.random.default_rng(0))
    x = np.array([gaps.next()[(6, 3)] for _ in range(20000)])
    assert x.mean() == pytest.approx(0.3, abs=0.03)
    runs = np.diff(np.flatnonzero(np.diff(np.r_[0, x, 0].astype(int))))[::2]
    assert runs.mean() == pytest.approx(5, abs=0.7)

def test_same_seed_gives_same_input_to_stock_and_prevention():
    a = cup.run(cup.Case(invalid=0.4, seed=3), 40)
    b = cup.run(cup.Case(invalid=0.4, seed=3), 40, prevention='hold')
    assert a.inputs == b.inputs
    assert any(x != y for x, y in zip(a.where, b.where))

def test_a_lost_follower_keeps_its_last_point():
    r = cup.run(cup.Case(lost=True, seed=1), 200)
    assert len({f for f, _ in r.inputs}) == 1
    assert {'edge', 'background'} & {cup.place_at(r, i, r.inputs[i][0]) for i in range(200)}      # the subject has moved on

def test_a_follower_finds_a_briefly_hidden_subject_and_restarts_after_a_long_time():
    short = cup.run(cup.Case(hidden=(20, 28), seed=1), 60)
    assert len({f for f, _ in short.inputs[19:28]}) == 1
    assert cup.place_at(short, 30, short.inputs[30][0]) == 'subject'
    long = cup.run(cup.Case(hidden=(20, 50), seed=1), 60)
    assert len({f for f, _ in long.inputs[19:50]}) == 1
    assert long.inputs[50][0] == long.chosen[49].point

def lone_background(prevention, tuning=None):
    # the subject has nothing any more, two points of the background do
    c, pts = Choice(tuning, prevention), {p: (2, 0) for p in pc.POINTS}
    for i in range(12):
        c.step(1000 + 33 * i, FLAT, (6, 3))
    pts[(8, 3)] = pts[(8, 4)] = (0, 1400)
    return [c.step(1396 + 33 * i, pts, (6, 3)) for i in range(40)]

def test_stock_takes_the_background_when_it_alone_measures():
    assert lone_background(None)[0].point in ((8, 3), (8, 4))

@pytest.mark.parametrize('name', ['hold 700 ms', 'distance'])
def test_preventions_wait_for_the_subject_but_not_for_ever(name):
    out = lone_background(prevent.make(name))
    assert not any(r.valid for r in out[:19]) and all(r.valid for r in out[25:])

@pytest.mark.parametrize('name', list(prevent.PREVENTIONS))
def test_every_prevention_runs(name):
    cup.run(cup.Case(invalid=.6, length=5, hidden=(20, 25), seed=2), 40, name)
