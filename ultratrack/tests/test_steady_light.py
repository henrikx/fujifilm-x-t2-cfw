"""UltraTrack's estimate of the light comes back to where it was (ultratrack/docs/study/brightness.md, "UltraTrack")."""
import os, sys
import numpy as np
import pytest
ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path[:0] = [os.path.join(ROOT, 'sim'), os.path.join(ROOT, 'sim', 'rebuild'), os.path.join(ROOT, 'scene')]
import anchor, exposure

class Level(anchor.Tracker):
    """Only what measures the light."""
    def __init__(s, picture, steady=True):
        s.steady_light, s.light, s.owed, s.px, s.py, s.time = steady, anchor.ONE, anchor.ONE, 320 * 16, 240 * 16, 0
        s.pyramid = type('', (), dict(rows={40: (0, 26)}, cols={40: (0, 40)}))
        s.last = picture
        s.measure(True, 0, 0)
    def next(s, picture, dx=0, dy=0):
        last, s.last, s.time = s.last, picture, s.time + 33
        if s.steady_light:
            s.measure(False, dx, dy)
        else:
            s.light = s.light * anchor.brighter(last, picture, dx, dy) // anchor.ONE

def swung(steady, middle, turns=6):
    """The camera swings past a window. The exposure goes down with the window in the picture and up again after it, by 1.5 stops. -> how much the subject's brightness differs from the estimate, stops, at the end; it is as at the start."""
    rng = np.random.default_rng(3)
    light = np.exp2(rng.uniform(-4, 0, (26, 200)))
    light[:, 95:105] = middle
    light[4:22, 130:150] = 6.
    def picture(x, ev):
        return (255 * exposure.tone(light[:, x:x + 40] * 2. ** ev)).astype(np.int16)
    t = Level(picture(80, 0), steady)
    x, ev, before = 80, 0., 80
    for way in [1, -1] * turns:
        for k in range(24):
            x += 2 * way
            seen = 130 < x + 34 and way > 0 or x + 40 > 131
            ev = float(np.clip(ev + (-.13 if seen else .13), -1.5, 0))
            t.next(picture(x, ev), -(x - before) * 16 * 16)
            before = x
    for k in range(12):
        ev = min(ev + .13, 0.)
        t.next(picture(x, ev))
    return abs(np.log2(t.light / anchor.ONE))

@pytest.mark.parametrize('middle', [.05, .18, .4])
def test_the_light_comes_back_to_where_it_was(middle):
    assert swung(True, middle) < .3                              # after twelve swings

def test_it_drifted_before():
    assert swung(False, .18) > 1.5

def test_other_things_in_the_picture_are_not_a_change_of_the_light():
    rng = np.random.default_rng(4)
    one, two = (rng.integers(20, 230, (26, 40)).astype(np.int16) for _ in range(2))
    t = Level(one)
    for _ in range(32):
        t.next(two)
        assert t.light == anchor.ONE
    t.next((two * .8).astype(np.int16))                         # after a second it goes on from there
    assert abs(t.light / anchor.ONE - .8) < .02

@pytest.mark.parametrize('depth, cover', [(5, 40), (5, 90), (5, 160), (5, 250), (25, 40), (25, 160), (25, 250),
                                          pytest.param(25, 90, marks=pytest.mark.xfail(reason='a known limit: a quarter darker is taken for the light, and with a wrong movement the way back is not seen'))])
def test_something_that_covers_the_view_for_a_moment_does_not_change_the_light(depth, cover):
    """Nor if the picture is a little beside what it was before, as nobody can measure that meanwhile, and the cover looks like a movement of 80 px."""
    rng = np.random.default_rng(6)
    wide = np.clip(rng.normal(120, depth, (30, 50)), 10, 235).astype(np.int16)
    t = Level(wide[:26, :40])
    for _ in range(5):
        t.next(wide[:26, :40])
    for k in range(25):
        t.next(np.clip(rng.normal(cover, 8, (26, 40)), 0, 255).astype(np.int16), (k == 2) * 80 * 16)
    for _ in range(20):
        t.next(wide[2:28, 6:46])
    assert abs(t.light / anchor.ONE - 1) < .06

def test_a_change_of_half_a_level_a_picture_adds_up():
    rng = np.random.default_rng(5)
    a = rng.uniform(40, 120, (26, 40))
    t = Level(a.astype(np.int16))
    for k in range(1, 41):
        t.next((a * (1 + k * .006)).astype(np.int16))
    assert abs(t.light / anchor.ONE - 1.24) < .02

@pytest.mark.parametrize('kind', [None, 'neon'])
def test_a_spot_before_something_else_is_refused_in_more_light_too(kind):
    """The limit for how uneven the surroundings of a spot are went with the light once, and let twice as many wrong places through (ultratrack/docs/study/brightness.md)."""
    import blob, ultra_arm
    def picture(uneven):
        img = np.full((480, 640, 3), (150, 128, 128), np.uint8)
        img[::, ::, 0] += (np.kron(np.random.default_rng(1).integers(0, 2, (60, 80)), np.ones((8, 8), int)) * uneven).astype(np.uint8)
        y, x = np.ogrid[:480, :640]
        img[(y - 240) ** 2 + (x - 320) ** 2 < 14 ** 2] = 60, 128, 128
        return anchor.Pyramid(img)
    def find(light, uneven):
        b = blob.Blob(picture(0), 320 * 16, 240 * 16)                       # a new one each time: it remembers the others that it saw the time before
        b.lit = light
        return b.find(picture(uneven), 320 * 16, 240 * 16, 24)
    def check():
        assert b.r and find(4096, 0) and find(8192, 0)
        refused = [u for u in range(8, 61, 4) if not find(4096, u)]
        assert refused and refused == [u for u in range(8, 61, 4) if not find(8192, u)]
    if kind:
        with ultra_arm.Beside(kind, only=('spots',)):
            b = ultra_arm.blob.Blob(picture(0), 320 * 16, 240 * 16)
            check()
    else:
        b = blob.Blob(picture(0), 320 * 16, 240 * 16)
        check()
