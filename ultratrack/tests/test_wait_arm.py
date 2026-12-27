"""The choice of the focus point as ARM code (ultratrack/follow/wait.c) against class Wait of ultratrack/sim/guard.py, record by record. Needs ultratrack/follow/build.sh."""
import struct
import numpy as np
import pytest
import follow_arm, point_choice as pc
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A

guard = follow_arm.reference()
INFINITY = -5000
SEEN = ('point', 'index', 'valid', 'boxes', 'ok', 'state', 'reason', 'distance', 'output')

class Both:
    """The same records for the original with the Python rule and for the one with the C code."""
    def __init__(s, depth=pc.DEPTH, kind='neon', **kw):
        s.wait = guard.Wait()
        s.python, s.arm = pc.Choice(prevention=s.wait, depth=depth), follow_arm.Choice(kind, depth=depth, **kw)

    def __call__(s, time, points, follower=(6, 3), sure=True, lost=False, lens=None, size=4096):
        s.wait.size = size
        s.arm.shared('size', size)
        s.wait.lost, s.wait.sure_of_it, s.arm.sure = lost, sure and not lost, sure
        r = [c.step(time, points, follower, lost=lost, lens=lens) for c in (s.python, s.arm)]
        assert s.python.uses_phase == s.arm.uses_phase, time
        assert (s.python.once, s.python.in_focus) == (s.arm.once, s.arm.in_focus), time
        assert s.refused(s.python) == s.arm.refused, time
        for name in SEEN:
            assert getattr(r[0], name) == getattr(r[1], name), (time, name)
        return r[0]

    @staticmethod
    def refused(c):
        return follow_arm.Choice.refused.fget(c)

def same_leftovers(c):
    """In records at half press after a burst the original reads places on the stack that it never wrote (seen with the original alone). Ours leaves
    other things there than Python does, so for a comparison they are cleared behind the start of the choice."""
    c.e.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.mem_write(uc.reg_read(A.UC_ARM_REG_SP) - 0x1000, bytes(0x1000)), begin=pc.CHOOSE + 4, end=pc.CHOOSE + 4)

def story(rng, seconds, rate, depth):
    """Made-up records with everything the rule treats differently: noise, silence of the own point or of all, leaps, movement in depth, a follower lost or not sure."""
    t, f, base, speed, back = 1000., (int(rng.integers(0, 13)), int(rng.integers(0, 7))), 2000., 0., 15
    own, ring, sure, lost, wrong = .9, .8, 1., False, 0.
    for _ in range(int(seconds * rate)):
        t += rng.uniform(.6, 1.4) * 1000 / rate
        base += speed * depth / rate
        if rng.random() < 3 / rate:
            what = rng.integers(0, 9)
            own, ring = (own, ring) if what else rng.choice([(1, 1), (0, 1), (.5, .5), (0, .3), (0, 0), (1, 0)])
            speed = rng.uniform(-60, 60) * (rng.random() < .6) if what == 1 else speed
            base += rng.uniform(-30, 30) * depth if what == 2 else 0
            sure = rng.choice([1., 1., .7, 0.]) if what == 3 else sure
            lost = rng.random() < .5 if what == 4 else False if what < 7 else lost
            wrong = rng.choice([0, 0, .2, .6]) if what == 5 else wrong
            back = rng.choice([-20, 2, 5, 15]) if what == 6 else back
        base = float(np.clip(base, -4000, 7000))
        if rng.random() < .1:
            f = tuple(int(v) for v in np.clip(np.add(f, rng.integers(-1, 2, 2)), 0, (12, 6)))
        points = {}
        for p in pc.POINTS:
            near = max(abs(p[0] - f[0]), abs(p[1] - f[1])) <= 1
            ok = rng.random() < (own if p == f else ring)
            far = not near or rng.random() < wrong
            points[p] = (int(rng.integers(0, 2)), int(base - far * back * depth + rng.normal(0, .5 * depth))) if ok else (2, 0)
        yield int(t), points, f, bool(rng.random() < sure), bool(lost)

@pytest.mark.parametrize('rate', [7, 10, 30, 60, 97])
@pytest.mark.parametrize('depth', [12, 40, 111])
def test_record_by_record(rate, depth):
    n = {'refused': 0, 'held': 0, 'records': 0}
    for seed in range(6):
        both = Both(depth)
        for t, points, f, sure, lost in story(np.random.default_rng((seed, rate, depth)), 8 if rate > 20 else 20, rate, depth):
            both(t, points, f, sure, lost)
            n['records'] += 1
            n['refused'] += bool(both.arm.refused)
            n['held'] += both.wait.holds(t)
    assert min(n['refused'], n['held']) > n['records'] / 20, n          # else nothing was compared

def grows(rng, records):
    """The subject's size in a story: as its distance says, or anything else."""
    first, size, wrong = None, 4096., 0.
    for t, points, f, sure, lost in records:
        d = points[f][1] if points[f][0] < 2 else None
        first = first or d
        if rng.random() < .03:
            wrong = rng.choice([0, 0, .03, -.03])
        if d and first and wrong == 0:
            size += (float(np.clip(4096 * (d - INFINITY) / max(first - INFINITY, 1), 512, 49152)) - size) * .5
        size = float(np.clip(size * (1 + wrong), 512, 49152))
        yield t, points, f, sure, lost, int(size)

@pytest.mark.parametrize('kind', ['neon', 'near'])
@pytest.mark.parametrize('rate', [10, 45, 90])
@pytest.mark.parametrize('depth', [5, 40])
def test_record_by_record_while_its_size_changes(kind, rate, depth):
    n = {'grew': 0, 'sent': 0, 'records': 0}
    for seed in range(4):
        rng, both, lens = np.random.default_rng((seed, rate, depth, 9)), Both(depth, kind), None
        both.wait.INFINITY = INFINITY
        both.arm.infinity(INFINITY)
        for t, points, f, sure, lost, size in grows(rng, story(rng, 8 if rate > 20 else 20, rate, depth)):
            r = both(t, points, f, sure, lost, lens=lens, size=size)
            lens = r.output
            n['records'] += 1
            n['grew'] += both.wait.grew()
            n['sent'] += both.wait.steer is not None
    assert n['grew'] > n['records'] / 10 and n['sent'] > 10, n

@pytest.mark.parametrize('between', [55, 125, 240, 400])
@pytest.mark.parametrize('depth', [12, 40, 111])
def test_a_burst_after_a_half_press_record_by_record(between, depth):
    """Half press, burst, half press, burst of the same press. In a burst all points are refused only while the subject is
    seen at the side, and then the original neither scans nor measures again."""
    n = {'burst': 0, 'preferred': 0, 'left': 0, 'side': 0}
    for seed in range(6):
        both, late = Both(depth), 0
        same_leftovers(both.python), same_leftovers(both.arm)
        for k, (t, points, f, sure, lost) in enumerate(story(np.random.default_rng((seed, between, depth)), 8, 30, depth)):
            burst = k // 40 % 2
            both.python.mode = both.arm.mode = pc.BURST if burst else pc.MODE
            late += burst * between                         # a record per picture
            both(t + late, points, f, sure, lost)
            if burst:
                n['burst'] += 1
                refused = both.arm.refused
                measured = {p for p in both.arm.window_points(both.arm.args[1]) if points[p][0] < 2}
                if measured and refused == measured:
                    n['side'] += 1
                    assert not lost and not 3 <= f[0] <= 9
                    assert both.arm.uses_phase and both.arm.once
                n['preferred'] += bool(refused)
                n['left'] += bool(measured) and not refused
    assert min(n['preferred'], n['left'], n['side']) > n['burst'] / 20, n

@pytest.mark.parametrize('depth', [12, 40, 111])
def test_with_requests_of_all_kinds_the_lens_is_sent_to_the_same_place(depth):
    n = {'back': 0, 'in focus': 0, 'not': 0, 'to the original': 0}
    for seed in range(10):
        rng = np.random.default_rng((seed, depth))
        both, late, had = Both(depth), 0, False
        same_leftovers(both.python), same_leftovers(both.arm)
        for k, (t, points, f, sure, lost) in enumerate(story(rng, 8, 30, depth)):
            if k % 15 == 0:
                mode = int(rng.choice([pc.MODE, pc.MODE, pc.BURST, 0]))
            mode = pc.MODE if mode == 0 and k % 15 > 5 else mode           # after 3 s of others the window is left to the original, which class Wait does not know
            both.python.mode = both.arm.mode = mode
            late += 0 if mode == pc.MODE else 200
            w = both.wait
            both(t + late, points, f, sure, lost, lens=2 * depth + both.python.last.output if k and k % 90 > 45 else None)      # a lens that lags
            n['back'] += w.steer is not None and w.off is not None
            n['in focus'] += w.says is True
            n['not'] += w.says is False
            n['to the original'] += had and w.goal is None
            had = w.goal is not None
    assert min(n.values()) >= 5, n

@pytest.mark.parametrize('what', ['no half press', 'another press', 'not active', 'AF-S'])
def test_a_burst_is_the_original_without_a_half_press_of_ours(what):
    c, o = follow_arm.Choice('neon'), pc.Choice()
    if what != 'no half press':
        for k in range(20):
            one(c, k, still()), one(o, k, still())
    if what == 'AF-S':                                      # no records at half press but of kind 0
        c, o = follow_arm.Choice('neon'), pc.Choice()
        c.mode = o.mode = 0
        for k in range(20):
            assert one(c, k, still()) == one(o, k, still())
    if what == 'another press':
        c.press(3000 + 33 * 20)
    if what == 'not active':
        c.shared('active', 0)
    c.mode = o.mode = pc.BURST
    silent = {**still(blank=NEAR), (5, 4): (0, 2000), (6, 3): (0, 1000)}
    for k in range(20, 40):
        assert one(c, k, silent) == one(o, k, silent) and not c.refused, k

def test_nothing_is_told_to_the_follower_in_a_burst():
    c = follow_arm.Choice('neon')
    for k in range(10):
        one(c, k, still())
    count = lambda: c.e.read(c.sym['shared'] + 4 * (len(follow_arm.SHARED) - 1 + follow_arm.TOLD), 'I')
    n, c.mode = count(), pc.BURST
    for k in range(10, 20):
        one(c, k, still())
    assert n and count() == n and c.refused

def still(near=2000, back=1400, blank=()):
    return {p: (2, 0) if p in blank else (0, near if max(abs(p[0] - 6), abs(p[1] - 3)) <= 1 else back) for p in pc.POINTS}

NEAR = {(c, r) for c in (5, 6, 7) for r in (2, 3, 4)}

def test_a_lost_subject_keeps_the_focus_for_any_time():
    both = Both()
    for k in range(200):
        r = both(1000 + 33 * k, still(blank=() if k < 9 else NEAR), lost=k > 9)
        assert both.arm.uses_phase and (r.valid == (k <= 8))
    for k in range(200, 340):                   # nothing at all can be measured: as always, after a while its own scan
        both(1000 + 33 * k, still(blank=pc.POINTS), lost=True)
    assert not both.arm.uses_phase

def one(c, k, points=None, **kw):
    r = c.step(3000 + 33 * k, points or still(blank=() if k < 9 else NEAR), (6, 3), **kw)
    return r, c.uses_phase

def same_as_original(c, change=lambda c, k: None, records=90):
    o = pc.Choice()
    for k in range(records):
        change(c, k)
        assert one(c, k, lost=k > 9) == one(o, k, lost=k > 9), k

@pytest.mark.parametrize('what', ['not active', 'let go', 'movie dial', 'movie', 'press without a start', 'nothing from the follower', 'old results', 'face', 'single point', 'zone', 'other request', 'burst'])
def test_the_original_is_untouched_when_ours_does_not_follow(what):
    c = follow_arm.Choice('neon')
    if what in ('not active', 'face'):          # a face: begin() in choose.c does not take the start
        c.shared('active', 0)
    elif what == 'let go':                      # 0x1656 of the frame task: AF-ON let go, the half press is still held
        c.e.write(follow_arm.session.FOLLOW, 'B', 0)
    elif what == 'movie dial':
        c.e.write(follow_arm.DRIVE, 'B', 0x2c)
    elif what == 'movie':
        c.e.write(follow_arm.MOVIE_VIEW, 'B', 1)
    elif what == 'press without a start':
        c.press(1500, started=False)
    elif what == 'nothing from the follower':
        c.sure = None
    elif what == 'old results':                 # of a press long ago
        c.sure = None
        c.tell(1000, True)
    if what in ('single point', 'zone', 'other request', 'burst'):
        at, value = (4, {'other request': 8, 'burst': 2}[what]) if what in ('other request', 'burst') else (9, 1 if what == 'single point' else 7)
        r = c.record()
        c.e.uc.mem_write(r, bytes(0x1600))
        c.e.write(r + 4, 'B', 6), c.e.write(r + 10, 'B', 25), c.e.write(r + 9, 'B', 5), c.e.write(r + 0xb0, 'B', 2)
        c.e.write(r + 0xac, 'I', 1000), c.e.write(r + 0xb8, 'I', 1000), c.e.write(r + 0x12, 'H', 45), c.e.write(r + 0x30, 'H', 40)
        c.tell(1000, True)
        c.e.call(c.sym['on_choose'], r)
        assert c.e.read(r + 0xc4, 'B') == 2     # lost: every point refused
        c.e.write(r + at, 'B', value), c.e.write(r + 0xc4, 'B', 0)
        c.e.call(c.sym['on_choose'], r)
        assert c.e.read(r + 0xc4, 'B') == 0
        return
    same_as_original(c)

@pytest.mark.parametrize('pressed', [False, True])
def test_a_new_press_starts_anew(pressed):
    c = follow_arm.Choice('neon')
    for k in range(20):
        one(c, k, still())
    if pressed:
        c.press(3000 + 33 * 20)
    one(c, 20, still(near=1000))                # another subject: believed at once only after a press
    assert ((6, 3) in c.refused) != pressed

def test_the_follower_is_told_the_distance_at_its_matches():
    c, told = follow_arm.Choice('neon', depth=55), []
    for k in range(50):
        t, lost, blank = 1000 + 33 * k, k % 9 == 4, k % 7 == 3
        c.step(t, still(near=1500 + 10 * k, blank=[(6, 3)] if blank else ()), (6, 3), lost=lost)
        told += [] if lost or blank or not k else [(t, 1500 + 10 * k, 55)]      # in the first record of a press the original does not choose
        at = c.sym['shared'] + 4 * (len(follow_arm.SHARED) - 1 + follow_arm.TOLD)
        n = c.e.read(at, 'I')
        assert n == len(told) and (not n or struct.unpack('<Iii', c.e.uc.mem_read(at + 4 + 12 * ((n - 1) % follow_arm.READS), 12)) == told[-1])

def test_the_window_need_not_lie_around_the_followers_point():
    """The window is that of the request, the follower's place that of the frame closest to the exposure."""
    rng, c, w = np.random.default_rng(3), follow_arm.Choice('neon'), guard.Wait()
    class Given:
        depth, window_points = 40, staticmethod(pc.Choice.window_points)
    r = c.record()
    for k in range(400):
        t, f = 1000 + 30 * k, (int(rng.integers(0, 13)), int(rng.integers(0, 7)))
        center = tuple(int(v) for v in np.clip(np.add(f, rng.integers(-3, 4, 2)), 2, (10, 4)))
        x, y = np.add(pc.point_xy(f), rng.integers(-21, 22, 2))
        points = {p: (int(rng.choice([0, 1, 2])), int(rng.normal(2000, 90))) for p in pc.POINTS}
        w.lost, w.sure_of_it = bool(rng.random() < .05), bool(rng.random() < .8)
        c.e.uc.mem_write(r, bytes(0x1600))
        for off, fmt, v in ((4, 'B', 6), (10, 'B', 25), (9, 'B', 5), (0xc, 'B', min(k, 255)), (0x12, 'H', center[1] * 13 + center[0]), (0x30, 'H', 40), (0xa8, 'H', int(x)), (0xaa, 'H', int(y)),
                            (0xb0, 'B', 2 * w.lost), (0xac, 'I', t), (0xb8, 'I', t)):
            c.e.write(r + off, fmt, v)
        window = Given.window_points(center)
        for i, p in enumerate(window):
            c.e.write(r + 0xc4 + 0x68 * i, 'B', points[p][0]), c.e.write(r + 0xc6 + 0x68 * i, 'h', points[p][1])
        c.tell(t, w.sure_of_it)
        c.e.call(c.sym['on_choose'], r)
        allowed = w(Given, t, center, points, f)
        assert {p for i, p in enumerate(window) if c.e.read(r + 0xc4 + 0x68 * i, 'B') < 2} == {p for p in allowed if points[p][0] < 2}, k
