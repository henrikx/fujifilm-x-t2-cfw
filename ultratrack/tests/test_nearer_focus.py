"""Going nearer with a silent middle point: made-up readings of a subject that has come nearer, against what is right. Each record goes through class Wait of ultratrack/sim/guard.py
and ultratrack/follow/wait.c, which have to agree. Needs ultratrack/follow/build.sh."""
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

@KINDS
@pytest.mark.parametrize('known', (False, True))
def test_a_refusal_does_not_hold_off_the_scan_for_good(kind, known):
    """Nothing within one of its point can be read any more, but what is behind it can. If the points beside it have led the focus away before, its distance is not known,
    and only the camera's own scan finds it again. If it is known the focus stays, as always."""
    w = Walk(kind, 1)
    w.until(2000)
    if not known:
        w.until(3000, read=lambda w: readings(MIDDLE, FAR + 8 * DEPTH, False), sure=False)       # beside it something nearer, not sure: it leads
        w.until(5000, read=lambda w: readings(MIDDLE, FAR + 8 * DEPTH, False))
    assert (w.both.wait.goal is None) != known
    start = w.t
    while w.t < start + 9000 and w.both.python.uses_phase:
        w.until(w.t + 1, read=lambda w: readings(MIDDLE, 0, False, False))
    assert w.t > start + 8900 if known else 1000 < w.t - start < 3500

def leaves(t, near=7100, far=2850):
    """From 0.4 to 1 m in a second, in the lens's units with 40 to a depth of field: 177 depths, 71 of them left. It stands until 2000."""
    k = min(max(t - 2000, 0) / 1000, 1)
    return round(near / (1 + (near / far - 1) * k * k * (3 - 2 * k)))

def gone_away(kind, until):
    """(time, depths off) of a subject that goes away; its own point reads until then, those beside it always."""
    w, off = Walk(kind, 1), []
    w.lens = leaves(0)
    while w.t < 4000:
        d = leaves(w.t)
        w.until(w.t + 1, read=lambda w: readings(MIDDLE, d, w.t < until))
        off.append((w.t, abs(w.lens - d) / DEPTH))
    return off

@KINDS
@pytest.mark.parametrize('until', (9999, 2200))
def test_the_lens_goes_along_when_the_readings_go_away_step_by_step(kind, until):
    """The picture is blurred by then, so the size says nothing. The original takes each of these readings for an outlier, for most of a second. The points beside its own one can go on with it."""
    off = gone_away(kind, until)
    assert max(o for t, o in off if t < 2500) < 45
    assert max(o for t, o in off if t > 2500) < 8, off
    assert max(o for t, o in off if t > 3300) < 3

@KINDS
def test_the_points_beside_its_own_one_do_not_begin_to_go_away(kind):
    """Its own point is silent since before: a wall that slopes away beside a subject at rest reads the same. The price of the next test."""
    assert gone_away(kind, 1900)[-1][1] > 50

@KINDS
@pytest.mark.parametrize('slope', (1.5, 2.5, 4))
@pytest.mark.parametrize('own', (0, .3))
def test_a_wall_that_slopes_away_beside_a_subject_at_rest_does_not_lead_the_lens_away(kind, slope, own):
    """He swings a little: the columns beside its own point read the wall farther and farther away, `slope` depths a record, its own one nothing or now and then the subject."""
    for seed in range(6):
        rng, w = np.random.default_rng(seed), Walk(kind, 1)
        def wall(w):
            k, points = max(min(w.t, 2700) - 2000, 0) / 33, {}
            for p in pc.POINTS:
                d = FAR if p == MIDDLE else max(FAR - DEPTH * slope * (k + .5 * (p[0] - 6) * (k > 0)), 700)
                ok = p != MIDDLE or w.t < 2000 or w.t >= 4500 or rng.random() < own
                points[p] = 0 if ok else 2, round(d + rng.normal(0, .3 * DEPTH))
            return points
        assert abs(w.until(4500, read=wall)).max() < 4, seed          # as before the step by step rule: 3
        assert abs(w.until(5000, read=wall)[3:]).max() < 3, seed

@KINDS
def test_the_first_reading_is_no_step(kind):
    """Distances below 0, as some lenses have them far away: against nothing, 0, the first one would be a step away, and the largest of all."""
    w = Walk(kind, 1)
    w.lens = -400
    w.both.wait.INFINITY = -2000
    w.both.arm.infinity(-2000)
    for d in (-400, -400, -400, -441, -482, -482):
        w.until(w.t + 1, read=lambda w: readings(MIDDLE, d))
        assert w.both.wait.steps <= 2 and w.both.wait.leaving < 0

@KINDS
@pytest.mark.parametrize('beside', (True, False))
def test_a_point_on_the_edge_of_something_at_rest_does_not_go_away(kind, beside):
    """It reads the subject, what is behind it, and anything between: as in readings from a camera. The points beside it read the subject, or nothing."""
    rng, w, far = np.random.default_rng(5), Walk(kind, 1), 0
    w.until(2000)
    for _ in range(1500):
        def edge(w):
            points = readings(MIDDLE, FAR, True, beside)
            points[MIDDLE] = 0, round(FAR - DEPTH * (rng.random() < .5) * rng.uniform(0, 10))
            return points
        far += abs(w.until(w.t + 1, read=edge)[-1]) > 4
    assert far <= (20 if beside else 40)                     # as before that rule: 18 and 28

@pytest.mark.parametrize('seed', range(6))
def test_the_camera_code_goes_after_the_same_readings(seed):
    """Up and down between 0.4 and 3 m, with points that are silent, noisy or read what is behind it, and a follower that isn't sure: record by record, and often enough that it goes away step by step."""
    rng, w, there, n = np.random.default_rng((seed, 41)), Walk('neon', 1), 0., 0
    ms, own, ring, behind, sure = 1000, 1, 1, 0, 1
    for k in range(700):
        if k % 60 == 0:
            ms, own, ring, behind, sure = rng.choice([500, 1000, 3000]), rng.choice([0, .5, 1]), rng.choice([0, .5, 1]), rng.choice([0, 0, .2, .5]), rng.choice([.3, 1, 1])
        there += (1 if k // 60 % 2 else -1) * 33 / ms
        there = min(max(there, 0), 1)
        d, far = (round(7100 / (1 + v * there)) for v in (6.5, 9))
        points = {p: (0 if rng.random() < (own if p == MIDDLE else ring) else 2, round((far if rng.random() < behind or max(abs(p[0] - 6), abs(p[1] - 3)) > 1 else d) + rng.normal(0, .3 * DEPTH))) for p in pc.POINTS}
        w.lens = w.both(w.t, points, MIDDLE, sure=bool(rng.random() < sure), lens=w.lens, size=4096 if seed % 2 else round(4096 / (1 + 6.5 * there))).output
        n += w.both.wait.leaving == w.t
        w.t += 33
    assert n > 5
