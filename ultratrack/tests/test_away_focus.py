"""Going away (ultratrack/docs/study/going-nearer.md): made-up readings, as in test_nearer_focus.py. A farther reading is what the edge of a point sees all the time, so here the subject must not lose the lens to what is
behind it. Needs ultratrack/follow/build.sh."""
import pytest
import guard
from test_nearer_focus import BEHIND, DEPTH, FAR, KINDS, MIDDLE, SIDE, Walk, readings

def silent(w):
    return readings(MIDDLE, w.distance, False, False)

@KINDS
@pytest.mark.parametrize('to', (.8, .6, .4))
def test_a_farther_reading_is_right_at_once_if_it_is_as_much_smaller(kind, to):
    """Nothing could be read on the way. Without the size four readings and 160 ms, and then the camera's own rule for outliers."""
    w = Walk(kind, to)
    w.until(2000, read=lambda w: readings(MIDDLE, w.distance))
    w.until(2700, read=silent)
    assert abs(w.until(3000, read=lambda w: readings(MIDDLE, w.distance))[2:]).max() <= 3

@KINDS
@pytest.mark.parametrize('to', (.8, .5))
def test_the_lens_goes_with_it(kind, to):
    w = Walk(kind, to)
    assert abs(w.until(4000, read=lambda w: readings(MIDDLE, w.distance))).max() < 6

@KINDS
@pytest.mark.parametrize('size', (.95, .85, .7, .5))
@pytest.mark.parametrize('what', ('turned, own point beside it', 'half covered', 'in front', 'half of the background'))
def test_a_subject_that_stands_still_does_not_lose_the_lens_sooner(kind, size, what):
    """It looks smaller: it has turned, or something lies over a part of it. What is behind it is as doubtful as if it were as large as before."""
    def read(w):
        points = readings(MIDDLE, FAR)
        if w.t % 1000 < 400:
            if what == 'half covered':
                points = readings(MIDDLE, FAR, False)
                points[MIDDLE[0] + 1, MIDDLE[1]] = 0, BEHIND
            else:
                points[MIDDLE] = 0, {'in front': 3000, 'half of the background': (BEHIND + 700) // 2}.get(what, BEHIND)
        return points
    ways = []
    for told in 1, size:
        w = Walk(kind, 1)
        w.until(2000, read=lambda w: readings(MIDDLE, FAR))
        ways.append([])
        while w.t < 9000:
            w.until(w.t + 1, read=read, size=told if w.t > 2100 else 1)
            ways[-1].append(w.lens)
    assert ways[0] == ways[1]

@KINDS
@pytest.mark.parametrize('to', (.8, .6))
def test_once_read_nothing_farther_is_right_any_more(kind, to):
    """Two readings of something 10 depths behind it, in the middle of its own."""
    w = Walk(kind, to)
    w.until(2000, read=lambda w: readings(MIDDLE, w.distance))
    w.until(2700, read=silent)
    w.until(4500, read=lambda w: readings(MIDDLE, w.distance))
    w.until(4566, read=lambda w: readings(MIDDLE, w.distance - 10 * DEPTH))
    assert abs(w.until(7000, read=lambda w: readings(MIDDLE, w.distance))).max() < 1

@KINDS
@pytest.mark.parametrize('to', (.8, .6))
@pytest.mark.parametrize('ring', (True, False))
def test_the_points_beside_it_do_not_send_the_lens_to_the_background(kind, to, ring):
    """Its own point is silent, those beside it read what is behind it, no farther than it has become smaller. That is for its own point to say."""
    w = Walk(kind, to)
    w.until(2000, read=lambda w: readings(MIDDLE, w.distance))
    lens = w.lens
    w.until(5000, read=lambda w: readings(MIDDLE, round(FAR * to), False, ring))
    assert abs(w.lens - lens) < DEPTH / 4

@KINDS
@pytest.mark.parametrize('to', (.8, .5))
def test_the_focus_stays_when_it_goes_to_the_side(kind, to):
    w = Walk(kind, to)
    w.until(4000, read=lambda w: readings(MIDDLE, w.distance))
    assert abs(w.until(6000, SIDE, lambda w: readings(SIDE, BEHIND, False, False))).max() < 1

@KINDS
def test_becoming_smaller_at_the_side_does_not_send_the_lens_by_itself(kind):
    w = Walk(kind, .6)
    w.until(1900, read=lambda w: readings(MIDDLE, w.distance))
    w.until(4000, SIDE, lambda w: readings(SIDE, BEHIND, False, False))
    assert w.lens == FAR

@KINDS
def test_there_and_back(kind):
    """Nearer, then away again to where it was, within one press; its own point is silent on the way."""
    w = Walk(kind, 1.8)
    w.until(2000, read=lambda w: readings(MIDDLE, w.distance))
    w.until(2700, read=silent)
    assert abs(w.until(4000, read=lambda w: readings(MIDDLE, w.distance))[-20:]).max() < 1
    away = dict(size=1)
    w.until(4600, read=lambda w: readings(MIDDLE, FAR, False, False), **away)
    w.until(4700, read=lambda w: readings(MIDDLE, FAR), **away)
    assert abs(w.lens - FAR) <= 3 * DEPTH
