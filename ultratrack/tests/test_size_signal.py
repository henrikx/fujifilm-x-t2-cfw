"""ultratrack/sim/rebuild/size_signal.py: the size of what the square is on, on pictures made larger and smaller by a known amount."""
import os, sys
import numpy as np
import pytest
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sim', 'rebuild')]
import size_signal as ss

TEXTURE = np.random.default_rng(3).uniform(60, 200, (40, 40))

def picture(size, light=1.):
    """size: a number, or one across and another one down."""
    wide, high = size if isinstance(size, tuple) else (size, size)
    (i, f), (j, g) = ((i, np.clip(at - i, 0, 1)) for s in (wide, high) for at in [(np.arange(64) - 31.5) / s / 4 + 19.5] for i in [np.clip(at.astype(int), 0, 38)])
    rows = TEXTURE[j] * (1 - g[:, None]) + TEXTURE[j + 1] * g[:, None]
    return np.rint((rows[:, i] * (1 - f) + rows[:, i + 1] * f) * light).astype(np.int32)

def run(sizes, state=0, shift=(0, 0), light=1., metres=0, depth=40, focal=350):
    """5 pictures of the first size, 45 of each other."""
    signal = ss.Signal()
    all_ = [sizes[0]] * 5 + [s for s in sizes[1:] for _ in range(45)]
    return [signal.step(picture(s, light if i > 5 else 1.), 5000 + 33 * i, 33, state, shift, 1, 0, 1, metres and ss.way_of(metres, focal / 10), depth, focal) for i, s in enumerate(all_)], signal

@pytest.mark.parametrize('size, sign', ((1.25, 1), (.8, 0), (1.05, 0), (.95, 0), (1, 0)))
def test_direction(size, sign):                                # smaller says nothing: only nearer is searched
    out, _ = run([1, size])
    assert [x for x in out if x] == [sign] * bool(sign)

def test_measures_the_size():
    _, signal = run([1, 1.09])
    assert 1 + signal.change * 3 / 512 == pytest.approx(1.09, abs=.03)

def test_silent_in_a_movement_and_without_a_look():
    assert not any(run([1, 1.3], shift=(100, 0))[0])
    assert not any(run([1, 1.3], state=2)[0])                    # not seen when the look should have been taken

def test_darker_picture_is_no_change():
    assert not any(run([1] * 3, light=.6)[0])

def test_who_becomes_only_wider_turns_round():
    assert not any(run([1, (1.25, 1)])[0]) and not any(run([1, (1.25, 1)], metres=1)[0])
    assert any(run([1, (1.25, 1.25)])[0])

def test_the_limit_follows_the_depth_of_field():
    """7 % is 5 depths at 1 m; at 4 m 12 % is 2, and sharp all the same. Not known: 10 %."""
    asks = lambda *a, **kw: any(run(*a, **kw)[0])
    assert asks([1, 1.09], metres=1) and not asks([1, 1.09], metres=2) and not asks([1, 1.09])
    assert asks([1, 1.14]) and not asks([1, 1.14], metres=4) and asks([1, 1.14], metres=1, depth=0)
    assert not asks([1, 1.09], metres=1, depth=80)                                             # f/4

def test_never_asked_more_easily_than_before_farther_than_a_metre_and_a_half():
    signal = ss.Signal()
    for focal in (160, 350, 560, 900, 2000):
        for depth in (1, 10, 24, 40, 80, 400, 65535):
            for metres in (.3, 1, 1.45, 1.55, 2, 4, 30, 1000):
                way = ss.way_of(metres, focal / 10)
                limit, least = signal.least(way, depth, focal, ss.UNIT)
                near = metres < 1.5 and 4 * depth * 512 >= 3 * way                             # else less than any change that can be measured: as not known
                assert limit >= 8 and least == 12 if near else limit >= 17 and least == 22, (focal, depth, metres)
    for way, depth in ((0, 40), (-3, 40), (-32768, 65535), (3000, 0), (0, 0)):                   # not known
        assert signal.least(way, depth, 350, ss.UNIT) == (17, 22)
    for unit in (0, 1 << 15, 0xffff):                                                             # the lens doesn't say how far a unit goes
        assert signal.least(ss.way_of(.3), 1, 350, unit)[1] == 22
