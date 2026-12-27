"""How large the subject is against the press: ultratrack/sim/rebuild/grown.py, what the tracker makes of it, and ultratrack/follow/ultra_grown.c beside it, which needs ultratrack/follow/build.sh."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, grown, shown, ultra_arm

KINDS = pytest.param('plain', marks=pytest.mark.skipif(not os.path.exists('work/follow/plain.bin'), reason='ultratrack/follow/build.sh was not run')), 'neon', 'near'
START = 330, 235

def clouds(seed, n=1024):
    """Detail of every size, 40 to 220."""
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None])
    f[0, 0] = 1
    a = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(n, n))) / f ** 1.1)
    return np.clip(130 + 45 * (a - a.mean()) / a.std(), 40, 220)

FRONT, BACK = [[clouds(k + 3 * i) for i in range(3)] for k in (0, 40)]
MIPS = {}
def look_up(a, u, v, per):
    """The texture at (u, v), a pixel of the picture being `per` of it."""
    k = int(np.clip(round(np.log2(max(per, 1))), 0, 5))
    key = id(a), k
    if key not in MIPS:
        b = a
        for _ in range(k):
            b = (b[::2, ::2] + b[1::2, ::2] + b[::2, 1::2] + b[1::2, 1::2]) / 4
        MIPS[key] = b
    b = MIPS[key]
    n = len(b)
    u, v = u / 2 ** k - .5, v / 2 ** k - .5
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    f, g, i, j = u - i, v - j, i % n, j % n
    return (b[j, i] * (1 - f) + b[j, (i + 1) % n] * f) * (1 - g) + (b[(j + 1) % n, i] * (1 - f) + b[(j + 1) % n, (i + 1) % n] * f) * g

def picture(size, at=START, half=60, seed=0, noise=1.5, cover=False):
    """A square subject of 2 * half pixels at the press, `size` times as large now, before a background that stays. cover: something else lies over all of it; 'plain': something plain over the
    whole picture; 'black': no light at all."""
    y, x = np.mgrid[0:240, 0:320] * 2. + 1
    u, v = (x - at[0]) / size, (y - at[1]) / size
    on = np.maximum(abs(u), abs(v)) < half
    planes = [np.where(on, look_up(FRONT[i], u * 4 + 500, v * 4 + 500, 8 / size), .6 * look_up(BACK[i], x, y, 2) + 20) for i in range(3)]
    a = np.stack([planes[0], *(128 + (p - 128) / 4 for p in planes[1:])], 2)
    if cover:
        a[60:180, 100:230] = 60, 150, 110
    if cover in ('plain', 'black'):
        a[:] = (0, 128, 128) if cover == 'black' else (80, 140, 112)
        noise = 0 if cover == 'black' else noise
    a = np.clip(a + np.random.default_rng((seed, 5)).normal(0, noise, a.shape), 0, 255)
    levels = {}
    for w in ultra_arm.WIDTHS:
        levels[w] = a.astype(np.uint8)
        a = (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
    p = anchor.Pyramid.of(ultra_arm.as_camera(levels))
    return p

def track(sizes, at=lambda k: START, dt=12, start=START, **kw):
    t = anchor.Tracker(start)
    for k, z in enumerate(sizes):
        yield z, t.step(picture(z, at(k), seed=k, **kw), 1000 + dt * k), t

def nearer(to, frames, still=12, after=20):
    """At one speed, as somebody who walks."""
    return [1] * still + [1 / (1 + (1 / to - 1) * k / frames) for k in range(1, frames + 1)] + [to] * after

@pytest.mark.parametrize('to, frames', ((1.6, 60), (3, 80), (7.5, 120), (.8, 14), (.6, 60), (.4, 80), (.4, 30)))
def test_the_size_is_known_all_the_way(to, frames):
    for z, r, t in track(nearer(to, frames)):
        assert abs(t.size.total / 4096 / z - 1) < .12
        assert r.state == anchor.LOCKED
    assert abs(t.size.total / 4096 / to - 1) < .08

def test_a_little_smaller_is_no_more_unlike_than_a_little_larger():
    """Smaller sizes were read in a finer picture than the look: that alone kept the size where it was."""
    z, p = grown.Size(), picture(1)
    z.look(p, START[0] * 16, START[1] * 16)
    for size in (.8, .7):
        p = picture(size)
        cost = lambda k: z.unlike(z.window(p, START[0] * 16, START[1] * 16, int(4096 * k)))[0]
        assert cost(size) + 10 < cost(.96) <= cost(1) + 1

@pytest.mark.parametrize('half, to', ((60, .4), (110, .15), (110, .5)))
def test_the_square_shrinks_with_it_and_grows_again(half, to):
    way = nearer(to, 60, after=10)
    out = [(z, r.drawn.side, r.state) for z, r, _ in track(way + way[::-1], half=half)]
    before, there = out[0][1], out[len(way) - 1][1]
    assert abs(there - max(before * to, shown.SMALLEST)) <= .08 * before * to + 2
    assert abs(out[-1][1] / before - 1) < .15
    assert all(v[2] == anchor.LOCKED for v in out)

def test_the_square_grows_with_it():
    out = [(z, r.drawn.side) for z, r, _ in track(nearer(3, 80))]
    first = out[0][1]
    assert all(s == first for z, s in out[:12])
    assert all(min(first * z, shown.LARGEST) * .8 <= s <= first * z * 1.2 for z, s in out)
    assert [s for _, s in out] == sorted(s for _, s in out)                # it does not pump

@pytest.mark.parametrize('seed', range(3))
def test_at_rest_the_square_stays_as_it_is(seed):
    rng = np.random.default_rng(seed)
    shake = np.cumsum(rng.normal(0, 1.5, (90, 2)), 0)
    out = list(r.drawn.side for _, r, t in track([1] * 90, lambda k: np.add(START, shake[k]), noise=3))
    assert len(set(out)) == 1

def test_something_that_goes_by_changes_nothing():
    t, sides = anchor.Tracker(START), []
    for k in range(70):
        sides.append(t.step(picture(1, seed=k, cover=30 <= k < 42), 1000 + 12 * k).drawn.side)
    assert set(sides) == {sides[0]} and t.known_at == t.learned == 4096

def covered(cover, to, frames, first, last, half=60, start=START, noise=.7):
    """It grows, and is covered in the frames first to last - 1."""
    t = anchor.Tracker(start)
    for k, z in enumerate(nearer(to, frames, after=40)):
        yield k, t.step(picture(z, half=half, seed=k, noise=noise, cover=cover if first <= k < last else False), 1000 + 25 * k), t

@pytest.mark.parametrize('half', (25, 60))
@pytest.mark.parametrize('to', (.6, .75, .9, 1.1, 1.3, 1.5))
@pytest.mark.parametrize('cover, frames', (('plain', 14), ('black', 3)))
def test_a_plain_or_black_picture_is_not_the_subject_grown_or_shrunk(cover, frames, to, half):
    """Any look fits something plain once its contrast is taken down to that. After it the subject is found again."""
    for k, r, t in covered(cover, to, 24, 34, 34 + frames, half):
        assert (r.state == anchor.LOCKED) == (not 34 <= k < 34 + frames) or 0 <= k - 34 - frames < 4, k
        if k == 33:
            first, size, place = t.first, t.size.total, (r.x, r.y)
        if 34 <= k < 34 + frames:
            assert t.first is first and t.size.total == size
    assert max(abs(r.x - place[0]), abs(r.y - place[1])) < 8

@pytest.mark.parametrize('to', (1.3, .7))
@pytest.mark.parametrize('what', ('left behind', 'outside'))
def test_the_size_does_not_make_a_place_green_that_was_given_up(what, to):
    for *_, t in track(nearer(to, 12)):
        pass
    t.state, t.learned, t.size.steady, t.size.cost, t.size.off = anchor.ANCHORED, 4096, 20, 10, (0, 0)
    t.size.step = lambda *a: True
    if what == 'outside':
        t.px = -20
    else:
        t.gone = 3
    t.grow()
    assert t.state == anchor.ANCHORED
    t.px, t.gone = START[0] * 16, 0
    t.grow()
    assert t.state == anchor.LOCKED

@pytest.mark.parametrize('cover, frames', (('plain', 14), ('black', 3), ('black', 30)))
def test_the_camera_code_does_the_same_before_something_plain(cover, frames):
    with ultra_arm.Beside('neon', only=('step',)):
        for _ in covered(cover, 1.4, 16, 22, 22 + frames):
            pass

def test_the_camera_code_does_the_same_when_it_goes_out_of_the_picture():
    with ultra_arm.Beside('neon', only=('step',)):
        t = anchor.Tracker(START)
        for k, z in enumerate(nearer(2, 40, 5, 10)):
            t.step(picture(z, (START[0] - 9 * k, START[1]), seed=k), 1000 + 25 * k)

def test_the_squares_limits_and_its_slack():
    s = shown.Square(100)
    side = lambda size: (s.step(1000, 5000, 4000, True, 0, 0, int(4096 * size)), s.side)[1]
    assert [side(z) for z in (1, 1.05, .95, 1.05)] == [100] * 4            # noise
    assert side(2) in range(186, 201) and side(1.95) in range(186, 201)
    assert side(12) <= shown.LARGEST and side(.05) >= shown.SMALLEST

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('to, frames, kw', ((7.5, 110, {}), (.35, 60, {}), (.15, 60, dict(half=110)), (2.5, 60, dict(half=16)), (3, 40, dict(cover=True)), (1.5, 25, dict(half=9, start=(337, 239))), (2, 40, dict(dt=90))))
def test_the_camera_code_does_the_same(kind, to, frames, kw):
    with ultra_arm.Beside(kind, only=('step',)) as b:
        for _ in track(nearer(to, frames), **kw):
            pass
        assert b.whole.others() == b.whole.before
        assert len(b.calls['step']) == 32 + frames

@pytest.mark.parametrize('to', (4, .4))
def test_the_camera_code_does_the_same_when_it_is_covered_and_moves(to):
    rng = np.random.default_rng(4)
    with ultra_arm.Beside('neon', only=('step',)) as b:
        t, at = anchor.Tracker(START), np.array(START, float)
        for k, z in enumerate(nearer(to, 90)):
            at += rng.normal(0, 6, 2)
            t.step(picture(z, at, seed=k, cover=k in range(50, 60)), 1000 + 68 * (k // 3) + (0, 11, 34)[k % 3])

@pytest.mark.parametrize('half', (16, 60))
def test_a_frame_in_which_the_looks_are_taken_anew_is_not_too_dear(half):
    """Of 16 million instructions; also when it was found again only by its size, after a time in which something lay over it."""
    with ultra_arm.Beside('neon', count=True, only=('step',)) as b:
        for k, z in enumerate(nearer(2, 24, 5, 6)):
            if k == 0:
                t = anchor.Tracker(START)
            t.step(picture(z, half=half, seed=k, cover=10 <= k < 22), 1000 + 25 * k)
    assert max(n for n, _ in b.calls['step']) < 14e6
