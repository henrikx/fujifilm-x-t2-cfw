"""A spot before the sky that changes its size and tone, and others like it (Blob in ultratrack/sim/rebuild/blob.py; ultratrack/docs/birds.md). The C is compared in test_ultra_arm.py."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, blob

SKY = np.array((150, 128, 128))
DARK = -60, 0, 0

def picture(*spots, bars=(), seed=0):
    """Spots (x, y, half width, half height[, tone]) at 320 wide before the sky; bars: rectangles (x0, y0, x1, y1), dark."""
    yy, xx = np.mgrid[:240, :320]
    a = np.empty((240, 320, 3)); a[:] = SKY
    for x, y, rx, ry, *tone in spots:
        a[((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2 <= 1] = SKY + (tone[0] if tone else DARK)
    for l, t, r, b in bars:
        a[t:b, l:r] = SKY + DARK
    levels = {320: np.clip(a + np.random.default_rng(seed).normal(0, 1.5, a.shape), 0, 255)}
    for w in 160, 80, 40:
        b = levels[2 * w]
        levels[w] = (b[::2, ::2] + b[1::2, ::2] + b[::2, 1::2] + b[1::2, 1::2]) / 4
    return anchor.Pyramid.of({w: v.astype(np.uint8) for w, v in levels.items()}, 27)

at = lambda v: 32 * v + 16

class Follower:
    """Blob alone: looks for the spot where it was last."""
    def __init__(s, x, y, *spots, **kw):
        s.blob, s.x, s.y, s.time = blob.Blob(picture(*spots, **kw), at(x), at(y)), at(x), at(y), 0
        assert s.blob.r

    def see(s, *spots, **kw):
        """Where it is now at 320 wide, or None."""
        s.time += 17
        s.blob.time = s.time
        r = s.blob.find(picture(*spots, seed=s.time, **kw), s.x, s.y, 24)
        if r:
            s.blob.took(r)
            s.x, s.y = map(int, s.blob.place(r))
            return s.x / 32, s.y / 32

def near(place, x, y, by=4):
    return place is not None and max(abs(place[0] - x), abs(place[1] - y)) <= by

@pytest.fixture(params=(True, False), ids=('now', 'before'))
def now(request, monkeypatch):
    monkeypatch.setattr(blob, 'FLOCK', request.param)
    return request.param

def test_the_size_follows_a_bird_that_shows_its_whole_wings(now):
    f = Follower(100, 100, (100, 100, 5, 2))
    seen = [near(f.see((100 + k, 100, 5 + .3 * k, 2 + .5 * k)), 100 + k, 100) for k in range(24)]
    assert all(seen) == now
    if now:
        assert f.blob.r > 8

def test_and_back_to_its_edge():
    f = Follower(100, 100, (100, 100, 5, 2))
    for k in list(range(24)) + list(range(24, 0, -1)):
        assert near(f.see((100, 100, 5 + .1 * k, 2 + .5 * k)), 100, 100), k
        most = f.blob.r if k == 24 else 0 if not k else most
    assert most > 8 and f.blob.r < most

def test_the_tone_turns_over_in_the_sun(now):
    """The dark side of a gull, then the light one, which differs more from the sky; both are to be seen while it turns."""
    dark, light = np.array((-45, 0, 0)), np.array((100, 0, 0))
    f = Follower(100, 100, (100, 100, 6, 5, dark))
    for k in range(3):
        f.see((101, 100, 3, 5, light), (97, 100, 2, 5, dark))
    assert near(f.see((100, 100, 6, 5, light)), 100, 100, 5) == now

FLOCK = (100, 100), (140, 90), (75, 130), (120, 150)

def test_the_others_say_which_it_is_after_a_jolt(now):
    """The picture jumps by as much as from one bird to the next: the nearest is another one."""
    birds = lambda dx, dy: [(x + dx, y + dy, 6, 4) for x, y in FLOCK]
    f = Follower(100, 100, *birds(0, 0))
    for k in range(12):
        assert near(f.see(*birds(k, 0)), 100 + k, 100)
    place = f.see(*birds(11 - 22, 6))
    assert near(place, 100 + 11 - 22, 106) == now, place

def test_another_one_is_not_taken_when_it_is_gone():
    f = Follower(100, 100, *[(x, y, 6, 4) for x, y in FLOCK])
    for k in range(12):
        f.see(*[(x, y, 6, 4) for x, y in FLOCK])
    for k in range(6):
        assert f.see(*[(x, y, 6, 4) for x, y in FLOCK[1:]]) is None

def test_it_does_not_grow_into_one_that_passes_nearer():
    f = Follower(100, 100, (100, 100, 5, 4), (160, 100, 12, 10))
    small = f.blob.r
    for k in range(60):
        f.see((100, 100, 5, 4), (160 - 2 * k, 100, 12, 10))
    assert f.blob.r <= small + 1 and near(f.see((100, 100, 5, 4), (40, 100, 12, 10)), 100, 100)

def test_a_branch_is_no_bird():
    """What it comes to in the open sky: the size stays, and it isn't seen before the branch."""
    f = Follower(60, 100, (60, 100, 5, 4))
    size, wrong = f.blob.r, 0
    for k in range(40):
        p = f.see((60 + 2 * k, 100, 5, 4), bars=[(110, 0, 122, 240)])
        wrong += p is not None and not near(p, 60 + 2 * k, 100, 6)
    assert f.blob.r <= size + 1 and wrong <= 1

def test_before_leaves_all_is_as_before():
    """With detail all over the picture no others are looked for, and the size stays."""
    f = Follower(100, 100, (100, 100, 5, 2), (140, 90, 5, 2))
    f.blob.rich, size = True, f.blob.r
    for k in range(8):
        f.see((100, 100, 5 + .2 * k, 2 + .4 * k), (140, 90, 5, 2))
    assert f.blob.r == size and not f.blob.mates and not f.blob.flock()

def test_birds_that_cross_are_told_apart_by_how_they_move():
    """They are one spot for a while. How the other one moved, also when they touched already, says which is which after."""
    f = Follower(100, 100, (100, 100, 4, 3), (70, 88, 4, 3))
    for k in range(40):
        p = f.see((100, 100, 4, 3), (70 + 1.5 * k, 88 + .6 * k, 4, 3))
    assert near(p, 100, 100) and any(m.count > 5 for m in f.blob.mates)

def test_a_press_on_a_bird_from_the_edge_is_tried_again():
    """Nothing is to be seen at the press, then its wings."""
    seen = {}
    for blob.FLOCK in True, False:
        try:
            t = anchor.Tracker((200, 200))
            for k in range(30):
                r = t.step(picture(*[(100, 100, 6, 5)] * (k > 6), seed=k), 17 * k)
            seen[blob.FLOCK] = t.blob.r > 0 and r.state == anchor.LOCKED
        finally:
            blob.FLOCK = True
    assert seen == {True: True, False: False}
