"""UltraTrack's size signal as ARM code (ultratrack/follow/ultra_size.c) against the Python (ultratrack/sim/rebuild/size_signal.py). Needs ultratrack/follow/build.sh. On whole runs: ultratrack/sim/rebuild/size_arm.py."""
import os, struct, sys
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, size_arm, size_signal, ultra_arm

KINDS = 'near-plain', 'near'
TEXTURE = np.random.default_rng(3).uniform(40, 220, (200, 200))
SIDE, MIDDLE = (560 * 16, 250 * 16), (320 * 16, 240 * 16)

def picture(size=1, at=SIDE, light=1., noise=0, seed=0):
    """Everything around the place so much larger, or so much across and so much down; 160 x 120."""
    wide, high = size if isinstance(size, tuple) else (size, size)
    y, x = np.mgrid[0:120, 0:160].astype(float)
    v, u = (y - (at[1] / 64 - .5)) / high / 3 + 100, (x - (at[0] / 64 - .5)) / wide / 3 + 100
    v, u = v % 198, u % 198
    i, j = v.astype(int), u.astype(int)
    f, g = v - i, u - j
    a = (TEXTURE[i, j] * (1 - g) + TEXTURE[i, j + 1] * g) * (1 - f) + (TEXTURE[i + 1, j] * (1 - g) + TEXTURE[i + 1, j + 1] * g) * f
    return np.clip(a * light + np.random.default_rng(seed).normal(0, noise or 1e-9, a.shape), 0, 255).astype(np.uint8)

def follow(s, sizes, start=5000, dt=33, at=SIDE, **kw):
    """The Python's answers, which are the camera code's too."""
    return [s.frame(picture(z, at), start + k * dt, at, dt, **kw) for k, z in enumerate(sizes)]

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('size, sign', ((1.25, 1), (.8, 0), (1.04, 0), (.96, 0), (1, 0)))
def test_asks_when_the_size_has_changed(kind, size, sign):
    s = size_arm.Size(kind)
    out = follow(s, [1] * 12 + [size] * 45)
    assert [x for x in out if x] == ([sign] if sign else [])
    assert s.asks == bool(sign)

@pytest.mark.parametrize('kind', ('neon', 'plain'))
@pytest.mark.parametrize('size, lens, sign', ((1.25, {}, 1), (.8, {}, -1), (1.04, {}, 0), (.96, {}, 0), (1, {}, 0), ((.8, 1), {}, 0), (.93, dict(way=2849, depth=40), -1), (.93, dict(way=1424, depth=40), 0),
                                              (.93, dict(way=2849, depth=80), 0), (.86, {}, -1), (.86, dict(way=712, depth=40), 0)))
def test_smaller_is_asked_too_by_the_same_rules(kind, size, lens, sign):
    s = size_arm.Size(kind)
    assert [x for x in follow(s, [1] * 12 + [size] * 60, **lens) if x] == ([sign] if sign else [])

@pytest.mark.parametrize('size', (1.25, 1.12, .86, .8))
def test_says_by_how_much(size):
    """With STRAIGHT the search goes where this says (ultratrack/docs/study/focus-pulse.md)."""
    s = size_arm.Size('straight')
    assert sum(map(abs, follow(s, [1] * 12 + [size] * 45))) == 1
    changed, = struct.unpack('<i', s.arm.uc.mem_read(s.arm.sym['shared'] + size_arm.CHANGED, 4))
    assert changed == s.python.change and abs(1 + changed * 3 / 512 - size) < .02

@pytest.mark.parametrize('size, zoom, asks', ((1.25, 4, 0), (.8, 2, 0), (1.25, 3, 1)))
def test_the_zoom_was_turned(size, zoom, asks):
    """Larger or smaller in the picture, and nothing has moved: the size is taken anew. After that a change of size counts again."""
    s = size_arm.Size('straight')
    follow(s, [1] * 12)
    assert sum(map(abs, follow(s, [size] * 60, start=5000 + 12 * 33, zoom=zoom))) == asks
    if not asks:
        assert sum(map(abs, follow(s, [size * 1.25] * 60, start=5000 + 72 * 33, zoom=zoom))) == 1

def test_while_the_zoom_is_turning():
    """Step by step, some frames each, and the step is told a little late."""
    s, out = size_arm.Size('straight'), 0
    for k in range(200):
        n = min(max(k - 12, 0) // 6, 9)
        out += abs(s.frame(picture(1.06 ** n), 5000 + 33 * k, SIDE, zoom=3 + min(max(k - 15, 0) // 6, 9)))
    assert out == 0

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('size, lens, asks', (((1.25, 1), {}, 0), ((1.25, 1), dict(way=2849, depth=40), 0), (1.075, dict(way=2849, depth=40), 1), (1.075, dict(way=1424, depth=40), 0), (1.075, dict(way=2849, depth=80), 0),
                                              (1.075, dict(way=356, depth=5, unit=344), 1), (1.075, dict(way=178, depth=5, unit=344), 0), (1.075, dict(way=356, depth=10, unit=344), 0),
                                              *((1.075, dict(way=2849, depth=40) | bad, 0) for bad in (dict(unit=0), dict(unit=0xffff), dict(unit=0x8000), dict(focal=0), dict(focal=0xffff))),
                                              (1.14, {}, 1), (1.14, dict(way=89, depth=5, unit=344), 0), (1.14, dict(way=712, depth=40), 0), (1.14, dict(way=-5, depth=40), 1), (1.14, dict(way=2849), 1), (1.14, dict(way=2849, depth=40, reads=33), 1)))
def test_who_turns_and_how_far_away(kind, size, lens, asks):
    """Wider alone is nobody who comes nearer. 7.5 % count at 1 m (way 2849), not at 2 m nor at f/4; at 4 m 14 % are still sharp. Not known: 10 %.
    The same with 5 units in a depth of field, as a 35 mm f/2 has. A lens that doesn't say how far a unit goes, or its focal length, is never near."""
    s = size_arm.Size(kind)
    assert sum(follow(s, [1] * 12 + [size] * 60, **lens)) == asks

@pytest.mark.parametrize('infinity', (500, 0, -400, 32767, -32768))
def test_any_lens(infinity):
    """No division by zero and no overflow: places from end to end, any depth of field and focal length."""
    s, rng = size_arm.Size(), np.random.default_rng(infinity & 0xffff)
    signs = 0
    for k in range(9 * 50):
        if k % 50 == 0:                         # a new press each time
            way = int(rng.choice((-32768, 32767, infinity, infinity + 1, infinity + 2, infinity - 1, *rng.integers(-32768, 32768, 6)))) - infinity
            way = min(max(way, -32768 - infinity), 32767 - infinity)
            depth, focal, unit = (int(rng.choice((0, 1, 40, 65535, int(rng.integers(65536))))) for _ in range(3))
        press = 2 * (k // 50) + 1
        signs += s.frame(picture(1.3 if k % 50 > 8 else 1), 5000 + 200 * k, SIDE, 33, held=press, pressed=press, way=way, depth=depth, focal=focal, infinity=infinity, reads=k, unit=unit)
    assert signs

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('band, side', ((27, 0), (60, 0), (27, anchor.SIDE)))
def test_at_the_edges_of_the_picture(kind, band, side):
    """In 3:2, 16:9 and 1:1; also beside the picture, where only the scene holds the place."""
    for at in ((side * 16 + 5, 300 * 16), ((639 - side) * 16, band * 16), (600 * 16, (479 - band) * 16 + 15), (-319 * 16, 250 * 16), (950 * 16, -300 * 16), (321, 800 * 16)):
        s = size_arm.Size(kind, band=band, side=side)
        follow(s, [1] * 10 + [1.3] * 20 + [.6] * 14, at=at)
        assert s.python.sizes > 10
        assert s.python.detail or s.asks or not (0 <= at[0] < 640 * 16 and 0 <= at[1] < 480 * 16)

@pytest.mark.parametrize('kind', KINDS)
def test_black_white_and_flat_pictures(kind):
    s = size_arm.Size(kind)
    y, x = np.mgrid[0:120, 0:160]
    chess = ((x // 3 + y // 3) % 2 * 255).astype(np.uint8)
    pictures = [np.zeros((120, 160), np.uint8), chess, np.full((120, 160), 255, np.uint8), np.full((120, 160), 128, np.uint8), picture(), np.zeros((120, 160), np.uint8), picture(1.2), chess, picture(light=.1),
                picture(light=3), np.random.default_rng(1).integers(0, 256, (120, 160)).astype(np.uint8), 255 - chess, (x > 145) * np.uint8(255)]
    looks = set()
    for k in range(50 * len(pictures)):
        s.frame(pictures[k // 50], 5000 + 33 * k, SIDE, state=anchor.LOCKED)
        looks.add(int(s.python.detail))
    assert len(looks) > 3 and max(looks) > 65535                                    # more than 16 bits

@pytest.mark.parametrize('kind', (*KINDS, 'neon'))
def test_on_anything(kind):
    """Pictures, places, movements, states, gaps, presses and searches by chance."""
    rng, s = np.random.default_rng(5), size_arm.Size(kind)
    time, pressed, held, searched, size, seen = 100, 1, 0, 0, 1., set()
    ways = set()
    for k in range(1200 if kind == 'plain' else 3000):
        dt = int(rng.choice((10, 17, 33, 50, 100, 700, 2500), p=(.15, .33, .44, .03, .03, .01, .01)))
        time += dt
        if rng.random() < .004:
            pressed = 2 * time + 1
        held = pressed if rng.random() < .996 else int(rng.choice((0, 1, pressed ^ 1)))
        searched += rng.random() < .004
        size = float(np.clip(size * (rng.uniform(.6, 1.6) if rng.random() < .015 else 1), .4, 2.5))
        at = tuple(int(v) for v in rng.integers((8000, 3000), (9900, 5000)))
        shift = tuple(int(v) for v in rng.integers(-2 * dt - 1, 2 * dt + 2, 2)) if rng.random() < .996 else (3000, 0)
        if k % 50 == 0:
            lens = dict(way=int(rng.choice((0, -3, 60, 900, 2849, 9000))), depth=int(rng.choice((0, 10, 40, 200))), focal=int(rng.choice((160, 350, 900))), unit=int(rng.choice((43, 344))), reads=int(rng.integers(0, 70)))
        sign = s.frame(picture(size if k % 300 < 240 else (size, 1), at, rng.uniform(.9, 1.1), 2, k), time, at, dt, int(rng.choice(3, p=(.8, .1, .1))), shift, held, searched, pressed, **lens)
        seen.add((bool(s.python.detail), s.python.index))
        ways.add(sign)
    assert len(seen) == 8 and (ways == ({0, 1, -1} if kind == 'neon' else {0, 1}) or kind == 'near-plain')

def test_silent_until_the_search_has_ended_and_three_seconds_between_tries():
    def asks(searched_at, sizes):
        s, out = size_arm.Size(), []
        for k in range(300):
            t = 5000 + 33 * k
            if s.frame(picture(sizes(k)), t, SIDE, searched=int(bool(out) and t >= out[0] + searched_at)):
                out.append(t)
        return s, out
    grows = lambda k: 1.25 ** min(k // 40, 3)
    s, out = asks(400, grows)
    assert len(out) >= 2 and 3000 <= out[1] - out[0] < 4500
    # nothing is read during the search: that would be unsharp
    s = size_arm.Size()
    out = follow(s, [1] * 12 + [1.25] * 45)
    t0 = 5000 + 33 * out.index(1)
    for k in range(60):
        t, before = 5000 + 33 * (57 + k), s.python.sizes
        s.frame(picture(1.25), t, SIDE)
        assert (s.python.sizes > before) == (t >= t0 + 1500), t - t0

def test_without_a_search_the_size_stays_the_old_one():
    """An ask that was not taken, or a search without a result: the changed size was the usual one from then on, and nothing was asked again."""
    s = size_arm.Size()
    out = follow(s, [1] * 12 + [1.25] * 250)
    asks = [33 * k for k, v in enumerate(out) if v]
    assert len(asks) == 3 and all(3000 <= b - a < 3400 for a, b in zip(asks, asks[1:]))

def test_smaller_and_back_again_is_no_change():
    """The focus is still where the subject was at first. Only without the look to both sides."""
    s = size_arm.Size('near')
    assert not any(follow(s, [1] * 12 + [.8] * 60 + [1] * 60))

@pytest.mark.parametrize('other', (dict(held=0), dict(held=3), dict(searched=1), dict(held=3, pressed=3)))
def test_begins_anew(other):
    """Not held, a press not held yet, a search that has ended, a new press that is held at once: the look goes, and the size from before says nothing."""
    s = size_arm.Size()
    follow(s, [1] * 10)
    assert s.python.detail
    s.frame(picture(1.25), 5330, SIDE, **other)
    assert not s.python.detail
    assert not any(follow(s, [1.25] * 40, 5363, **{**other, 'held': other.get('pressed', 1)}))
    assert s.python.detail

def test_costs_next_to_nothing_when_not_held():
    s = size_arm.Size(count=True)
    follow(s, [1] * 5, held=0)
    assert max(s.spent) < 60
    follow(s, [1] * 12 + [1.75] * 12 + [.6] * 12)
    assert max(s.spent) < 70000

def test_writes_only_its_own():
    s = size_arm.Size()
    sym, own = s.arm.sym, []
    low, end = sym['scratch'], sym['scratch'] + 700 * 64
    kept, shared = sym['size_kept'], sym['shared']
    s.arm.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, a, n, v, _: own.append((a, n)), begin=0x100000, end=0x1fffff)
    follow(s, [1] * 12 + [1.3] * 45)
    assert s.asks == 1
    for a, n in own:
        assert low <= a and a + n <= end or kept <= a and a + n <= kept + size_arm.LOOK + 560 or a in (shared + size_arm.ASKED, shared + size_arm.ASKED_COUNT), hex(a)
    assert end <= min(v for v in sym.values() if v > low)

@pytest.mark.parametrize('case', ('turn:hard:200', 'smallwalk:hard:16+press', 'runner:hard:50', 'photo:belfast_farmhouse.0:120+press'))
def test_the_tracking_does_not_change_by_a_bit(case):
    assert size_arm.beside_the_tracking(case, 3324, 45) > 5

def test_in_the_camera():
    """Behind the original's follower: UltraTrack reports what the Python does, as in test_ultra_camera.py, and the signal is called with the pictures of each frame."""
    from test_ultra_camera import Camera, World, frame_times, turn, START
    c, w = Camera(), World(3, 'hard', turn(0), lambda t: START)
    kept, shared = c.sym['size_kept'], c.sym['shared']
    c.uc.mem_write(kept, bytes(size_arm.LOOK + 563))
    looks = []
    for t in frame_times(900, 30):
        c.write(shared + size_arm.HELD, 'I', c.read(shared, 'I') if t > 300 else 0)
        c.live_frame(w.frame(t))
        looks.append(c.read(kept + 12, 'I'))
    assert not looks[0] and looks[-1] and c.read(kept + 18, 'B') + c.read(kept + 21, 'B')
    assert c.read(shared + size_arm.ASKED_COUNT, 'I') == 0

def test_a_press_in_the_middle_of_a_frame_is_not_what_is_asked_for():
    """The other core writes the new press while the old one is being measured: Size.beside() wants the old one's number."""
    s = size_arm.Size()
    sym = s.arm.sym
    s.arm.uc.hook_add(UC_HOOK_CODE, lambda *_: s.arm.put('shared', 7), begin=sym['read_as'] & ~1, end=sym['read_as'] & ~1)
    follow(s, [1] * 12 + [1.25] * 45)
    assert s.asks == 1
