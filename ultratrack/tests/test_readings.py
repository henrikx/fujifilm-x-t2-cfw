"""The model of the focus readings (ultratrack/sim/readings.py)."""
import numpy as np
import pytest
import point_choice as pc, readings as rd, slip
from readings import Readings, combine
from tracker import DEPTH

RNG = np.random.default_rng(3)
TEXTURE = np.clip(110 + 14 * slip.blur(RNG.normal(0, 1, (480, 640)), 1.5) / .19, 0, 255).astype(np.uint8)
FLAT = np.full((480, 640), 110, np.uint8)
MIDDLE = (6, 3)

def one(picture, position, setting='easy', n=1, **kw):
    r = Readings(33 * np.arange(n), [picture] * n, [position] * n, setting, **kw)
    return [r(t) for t in r.times]

@pytest.mark.parametrize('position', (400, 1200, 2000, 2400, 3200))
def test_one_surface_gives_its_distance(position):
    got = one(TEXTURE, np.full((480, 640), position, np.float32))[0]
    v = [d for q, d in got.values() if q == 0]
    assert len(v) > 80 and np.median(abs(np.array(v) - position)) < 1.5 * DEPTH

def test_a_plain_area_gives_nothing():
    for name in rd.SETTINGS:
        got = one(FLAT, np.full((480, 640), 2000, np.float32), name)[0]
        assert sum(q == 0 for q, _ in got.values()) <= 3

def test_neighbouring_records_are_alike_while_the_camera_is_still():
    step = rd.from_surfaces([(300, 240, 40, 400, 2000)], 1200)
    v = np.array([g[MIDDLE] for g in one(TEXTURE, step, n=20)])
    v = v[v[:, 0] == 0, 1]
    assert len(v) >= 15 and np.abs(np.diff(v)).max() < 3 * DEPTH

def test_a_mixed_area_gives_the_distance_with_the_contrast():
    half = rd.from_surfaces([(320 - 160, 240, 320, 480, 2000)], 1200)
    x, _ = pc.point_xy(MIDDLE)
    half = np.roll(half, x - 320, 1)
    near, far = TEXTURE.copy(), TEXTURE.copy()
    near[:, x:], far[:, :x] = 110, 110
    parts = lambda a: Readings([0], [a], [half], 'easy').parts(0)[0][pc.POINTS.index(MIDDLE)] + 2000
    a, b, both = (float(np.median(parts(k))) for k in (near, far, TEXTURE))
    assert abs(a - 2000) < 3 * DEPTH and abs(b - 1200) < 5 * DEPTH and b < both < a

def test_the_delay_shows_the_older_picture():
    r = Readings([0, 33, 67, 100], [TEXTURE] * 4, [np.full((480, 640), p, np.float32) for p in (2000, 2000, 1200, 1200)], 'likely')
    assert [r.seen(t) for t in r.times] == [0, 0, 1, 2]

def test_combine_prefers_the_nearer_group_unless_the_other_is_clearly_bigger():
    ok = [True] * 12
    assert combine([200] * 5 + [-300] * 7, ok) == (200, 'group')
    assert combine([200] * 2 + [-300] * 10, ok) == (-300, 'group')
    assert combine([200] + [0] * 11, [False] * 11 + [True]) == (None, 'too few')
    spread = [-60 * k for k in (3, 9, 1, 11, 4, 8, 2, 10, 5, 7, 6, 12)]
    assert combine(spread, ok)[1] == 'one side' and combine(sorted(spread), ok)[1] == 'slope'
    assert combine([20 * k - 110 for k in (3, 9, 1, 11, 4, 8, 2, 10, 5, 7, 6, 0)], ok) == (None, 'near, no agreement')

def test_combine_is_the_original_code():
    """0x18a5b54 run on random parts: the same value, and valid in the same cases."""
    import readings_original as original
    o, rng = original.Combine(), np.random.default_rng(1)
    for i in range(3000):
        centres = rng.normal(0, 40 * 4, 3)
        parts = np.round(rng.choice(centres, 12) + rng.normal(0, rng.choice((3, 12, 60)), 12))
        valid = rng.random(12) < rng.choice((.3, .7, 1))
        mine, why = combine(parts, valid)
        theirs, code = o(parts, valid)
        assert (mine is None) == (theirs is None), (i, why, code, sorted(parts[valid]))
        if mine is not None:
            assert abs(mine - theirs) <= 1, (i, why, code)
