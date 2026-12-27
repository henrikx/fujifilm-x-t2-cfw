"""Going nearer with a silent middle point: made-up readings of a subject that has come nearer, against what is right. Each record goes through class Wait of sim/guard.py
and follow/wait.c, which have to agree. Needs follow/build.sh."""
import numpy as np
import pytest
import guard, point_choice as pc
from test_wait_arm import Both

DEPTH, FAR, BEHIND = 40, 2000, 600
MIDDLE, SIDE = (6, 3), (1, 3)
KINDS = pytest.mark.parametrize('kind', ('neon', 'near'))

def readings(f, distance, own=True, ring=True, behind=BEHIND):
    """Of the points on the subject; those farther than one from the followed point read what is behind it."""
    out = {}
    for p in pc.POINTS:
        away = max(abs(p[0] - f[0]), abs(p[1] - f[1]))
        out[p] = (2, 0) if not 3 <= p[0] <= 9 or away == 0 and not own or away == 1 and not ring else (0, distance if away <= 1 else behind)
    return out

class Walk:
    """It stands for a second, grows in 600 ms, and stands. The own point reads for 900 ms only, if nothing else is said."""
    def __init__(s, kind, larger):
        s.both, s.larger, s.t, s.lens, s.kind = Both(DEPTH, kind), larger, 1000, FAR, kind
        s.both.wait.INFINITY = 0
        s.both.arm.infinity(0)

    @property
    def grown(s): return 1 + (s.larger - 1) * min(max(s.t - 2000, 0) / 600, 1)
    @property
    def distance(s): return round(FAR * s.grown)

    def until(s, end, f=MIDDLE, read=None, size=None, **kw):
        """How far off the lens is sent, depths, record by record."""
        out = []
        while s.t < end:
            points = (read or (lambda w: readings(f, w.distance, w.t < 1900)))(s)
            r = s.both(s.t, points, f, lens=s.lens, size=round(4096 * (s.grown if size is None else size)), **kw)
            s.lens = r.output
            out.append((r.output - s.distance) / DEPTH)
            s.t += 33
        return np.array(out)

@KINDS
@pytest.mark.parametrize('larger', (1.2, 1.6, 3))
def test_two_wrong_readings_at_rest_do_not_move_the_lens(kind, larger):
    """Its own point is silent since it stood far away. What was allowed because it had grown is over once its new distance was read."""
    w = Walk(kind, larger)
    assert abs(w.until(5000)[-30:]).max() < 1
    w.until(5066, read=lambda w: readings(MIDDLE, w.distance + 10 * DEPTH, False))
    assert abs(w.until(9000)).max() < 1

@KINDS
@pytest.mark.parametrize('larger', (1, 1.3, 1.6, 3))
@pytest.mark.parametrize('ring', (True, False))
def test_the_focus_stays_when_it_goes_to_the_side(kind, larger, ring):
    """Also when nothing at all was read since it has grown: then its size tells the distance."""
    w = Walk(kind, larger)
    assert abs(w.until(4000, read=lambda w: readings(MIDDLE, w.distance, w.t < 1900, ring or w.t < 1900))[-20:]).max() < 1
    assert abs(w.until(6000, SIDE, lambda w: readings(SIDE, BEHIND, False, False))).max() <= 3

@KINDS
def test_growing_at_the_side_does_not_send_the_lens_by_itself(kind):
    """There the short search looks."""
    w = Walk(kind, 1.5)
    w.until(1900)
    off = w.until(4000, SIDE, lambda w: readings(SIDE, BEHIND, False, False))
    assert w.lens == FAR

def test_nothing_changes_until_it_has_grown_by_an_eighth():
    """The same as with a follower that tells no size, whatever is read."""
    rng = np.random.default_rng(3)
    a, b = guard.Wait(), guard.Wait()
    ca, cb = (pc.Choice(prevention=w, depth=DEPTH) for w in (a, b))
    for k in range(3000):
        a.size, b.size = int(4096 * rng.uniform(.99, 1.11)), 4096
        a.sure_of_it = b.sure_of_it = bool(rng.random() < .9)
        f = (int(5 + rng.integers(0, 3)), 3) if k % 400 < 300 else (int(rng.integers(0, 13)), 3)
        points = {p: (int(rng.choice([0, 0, 0, 2])), int(rng.choice([2000, 2000, 2000, 1700, 2200, 600]) + rng.normal(0, 30))) for p in pc.POINTS}
        x, y = (c.step(1000 + 33 * k, points, f) for c in (ca, cb))
        assert (x.output, x.point, x.ok) == (y.output, y.point, y.ok), k

@KINDS
@pytest.mark.parametrize('larger', (1.6, 3))
def test_a_point_on_its_edge_that_reads_half_of_the_background_is_not_believed(kind, larger):
    """At the end of the way the own point reads something between the subject and what is behind it, the points beside it the subject. It is as large as if it were near: so it is near."""
    w = Walk(kind, larger)
    w.until(2600, read=lambda w: readings(MIDDLE, w.distance))
    def edge(w):
        points = readings(MIDDLE, w.distance)
        points[MIDDLE] = 0, round(BEHIND + (w.distance - BEHIND) * .6)
        return points
    assert abs(w.until(6000, read=edge)[-90:]).max() <= 3

@KINDS
@pytest.mark.parametrize('front', (1.05, 1.1))
@pytest.mark.parametrize('wrong', (1.1, 1.17))
def test_a_right_reading_is_not_doubted_because_the_press_was_read_a_little_too_near(kind, front, wrong):
    """The error at the press becomes as many times larger as the subject. The row under the own point sees something a little nearer (a table's edge, the ground): it would lead."""
    w = Walk(kind, 3)
    def table(w):
        points = readings(MIDDLE, w.distance)
        if w.t < 1600: points[MIDDLE] = 0, round(w.distance * wrong)
        for x in range(MIDDLE[0] - 1, MIDDLE[0] + 2): points[x, MIDDLE[1] + 1] = 0, round(w.distance * front)
        return points
    assert abs(w.until(7000, read=table)[-90:]).max() <= 3

@KINDS
def test_a_doubted_reading_is_believed_once_nothing_beside_it_says_what_the_size_says(kind):
    """The size can be wrong: something in front of its edge says what it says for a while, the own point another distance all the time."""
    w = Walk(kind, 1.6)
    w.until(2600, read=lambda w: readings(MIDDLE, w.distance))
    def farther(w):
        points = readings(MIDDLE, 2200, True, False)
        if w.t < 4000: points[7, 4] = 0, 3200
        return points
    w.until(4000, read=farther)
    assert w.lens > 3000
    w.until(4200, read=farther)
    assert w.both.wait.goal == 2200
    w.until(5200, read=farther)                             # the camera's own rule holds the lens for some time more
    assert abs(w.lens - 2200) < DEPTH

@KINDS
def test_a_size_that_no_reading_speaks_for_refuses_none(kind):
    """The size is told half as large again as it is."""
    w = Walk(kind, 1.6)
    w.until(2600, read=lambda w: readings(MIDDLE, w.distance), size=None)
    assert abs(w.until(4000, read=lambda w: readings(MIDDLE, w.distance), size=2.4)[-25:]).max() < 1

@KINDS
@pytest.mark.parametrize('size, records', ((1, 4), (1.3, 2)))
def test_a_leap_nearer_is_believed_sooner_if_it_has_grown(kind, size, records):
    """Farther than the size says, which lags behind in a fast approach: two readings are enough then, 100 ms of them as always if it has not grown."""
    w = Walk(kind, 1)
    w.until(2000, read=lambda w: readings(MIDDLE, FAR))
    n = 0
    while w.both.wait.goal != 3200 and n < 9:
        w.until(w.t + 1, read=lambda w: readings(MIDDLE, 3200), size=size)
        n += 1
    assert n == records
