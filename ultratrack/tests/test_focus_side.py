"""A subject outside of the columns 3 to 9, where the original forbids phase detection and scans the whole range by contrast. Needs ultratrack/follow/build.sh."""
import struct
import numpy as np
import pytest
from unicorn import arm_const as A
import follow_arm, guard, point_choice as pc
from test_wait_arm import Both

MAY, WHY, WINDOW = 0x176874c, 0x1be11a1, 1          # "may this request use phase detection?", its reason in words; 1: not with this window
# What the camera's settings are, for that function; its other reasons (light, lens) need adjustments that are not in the update
GIVEN = {0xd28194: pc.FOCAL, 0xd28f8c: 0, 0x1766d88: 0, 0x1773184: pc.MODE, 0x18ae194: 0, 0x1731c10: 0, 0x1731d3c: 1, 0x1731c44: 8}
INSIDE = range(3, 10)

def records(c, follower=(6, 3), n=10, start=1000, blank=False):
    for k in range(n):
        c.step(start + 33 * k, {p: (2, 0) if blank else (0, 2000) for p in pc.POINTS}, follower)

def forbidden(c, column):
    """Does the original's own code forbid phase detection with the follower's point in this column?"""
    e = c.e
    for at, v in GIVEN.items():
        if at not in e.stubs:
            e.stubs[at] = v, ''
            e.stub(at)
            e.uc.ctl_flush_tb()                         # ours has called some of them already
    c.place((column, 3))
    e.call(MAY)
    return e.read(WHY, 'B') == WINDOW

def test_the_original_forbids_phase_detection_outside_of_seven_columns():
    c = pc.Choice()
    records(c)
    assert [k for k in range(13) if not forbidden(c, k)] == list(INSIDE)

@pytest.mark.parametrize('kind', ['plain', 'neon'])
@pytest.mark.parametrize('mode', [pc.MODE, pc.BURST])
def test_with_ours_a_subject_that_was_in_focus_never_leads_to_the_scan(kind, mode):
    c = follow_arm.Choice(kind)
    records(c)
    c.mode = mode
    assert not any(forbidden(c, k) for k in range(13))

@pytest.mark.parametrize('what', ['nothing measured yet', 'another press', 'not active', 'press without a start', 'burst of another press', 'movie', 'follower stopped'])
def test_else_the_original_s_rule_holds(what):
    c = follow_arm.Choice('neon')
    records(c, blank=what == 'nothing measured yet')
    if what == 'another press':
        c.press(5000)
    if what == 'not active':
        c.shared('active', 0)
    if what == 'press without a start':
        c.press(5000, started=False)
    if what == 'burst of another press':
        c.press(5000)
        c.mode = pc.BURST
    if what == 'movie':
        c.e.write(follow_arm.MOVIE_VIEW, 'B', 1)
    if what == 'follower stopped':
        c.sure = None
        records(c, start=8000)
    assert [k for k in range(13) if not forbidden(c, k)] == list(INSIDE)

def test_the_window_is_the_reference_s():
    both = Both()
    for k in range(200):
        f = k * 5 % 13, k * 3 % 7
        both(1000 + 33 * k, {p: (0, 2000) if 3 <= p[0] <= 9 else (2, 0) for p in pc.POINTS}, f)
        center = both.arm.args[1]
        assert center == both.python.args[1] == (min(max(f[0], 3 if k else 2), 9 if k else 10), min(max(f[1], 2), 4)), k

ROOM = {p: (0, 1400) if 3 <= p[0] <= 9 else (2, 0) for p in pc.POINTS}             # only these columns have pixels for it

def scene(f, distance=2000):
    return {p: (0, distance) if v[0] == 0 and max(abs(p[0] - f[0]), abs(p[1] - f[1])) <= 1 else v for p, v in ROOM.items()}

@pytest.mark.parametrize('side', [0, 1, 2, 10, 11, 12])
@pytest.mark.parametrize('beside', ['the background', 'nothing', 'the subject'])
def test_the_focus_stays_while_the_subject_is_at_the_side_and_goes_on_when_it_is_back(side, beside):
    both, t = Both(), 1000
    for k in range(15):                                                             # rests in the middle, then moves within 0.2 s
        both(t := t + 33, scene((6, 3)), (6, 3))
    for k in range(120):                                                            # 4 s there
        f = side, 3
        points = ROOM if beside == 'the background' else scene(f) if beside == 'the subject' else {p: (2, 0) for p in pc.POINTS}
        r = both(t := t + 33, points, f)
        assert both.arm.uses_phase and abs(r.output - 2000) <= pc.DEPTH, k
    back = t                                                                        # back, and 12 depths of field nearer
    while not (both(t := t + 33, scene((5, 3), 2480), (5, 3)).output >= 2400):
        assert t - back < 400

@pytest.mark.parametrize('lost', [False, True])
def test_a_picture_without_any_reading_in_the_middle_still_leads_to_the_scan(lost):
    both = Both()
    for k in range(120):
        both(1000 + 33 * k, scene((6, 3)) if k < 15 else {p: (2, 0) for p in pc.POINTS}, (6, 3), lost=lost and k >= 15)
    assert not both.arm.uses_phase

def test_a_subject_that_comes_and_goes_over_the_border():
    """Seen with a hand-held camera: it rests on the border of the columns 2 and 3, and the background is seen beside it."""
    both = Both()
    for k in range(200):
        f = (6, 3) if k < 15 else (2 + (k // 3) % 2, 1)
        r = both(1000 + 33 * k, scene(f), f, sure=k % 7 != 0)
        assert both.arm.uses_phase and abs(r.output - 2000) <= pc.DEPTH, k

# --- the picture: with AF-C priority FOCUS the camera takes none while a result is "not in focus" (emulator/focus_priority.py) ---

RESULT, PUBLISH, ROOM_FOR_LOG = 0x17727ac, follow_arm.PUBLISH, 0x3d000000
CALLED = 0xd1f98c, 0x18aef5c, 0x176fbb8, 0x1767d44, 0xd3342c, 0x1769f28, 0x1772730, 0xd53dd0, 0xd1c5c0, 0x17692d8, 0x18aefd8, 0x176862c, PUBLISH

def told(c):
    """The original makes the request's result of the last record: 0 in focus, 2 not."""
    e, got = c.e, []
    for at in CALLED:
        if at not in e.stubs:
            e.stubs[at] = 0, ''
            e.stub(at)
    e.stubs[PUBLISH] = lambda r: got.append(e.read(r + 2, 'B')) or 0, ''
    e.write(0x1d02f68, 'B', c.mode)
    e.write(0x1d02f74, 'I', ROOM_FOR_LOG)
    if not c.__dict__.get('log'):
        e.uc.mem_map(ROOM_FOR_LOG, 0x300000)
        c.log = True
    index = e.read(pc.tracker.INDEX, 'H')
    e.write(pc.tracker.INDEX, 'H', index + 1)                   # the original is at the next record by then
    e.call(RESULT)
    e.write(pc.tracker.INDEX, 'H', index)
    return got[0]

NOTHING = {p: (2, 0) for p in pc.POINTS}

@pytest.mark.parametrize('mode', [pc.MODE, pc.BURST])
@pytest.mark.parametrize('beside', ['the background', 'nothing'])
def test_a_subject_in_focus_counts_as_in_focus_at_the_side(mode, beside):
    c, o = follow_arm.Choice('neon'), pc.Choice()
    records(c, n=20), records(o, n=20)
    assert told(c) == told(o) == 0
    c.mode = o.mode = mode
    for k in range(20, 140):
        c.step(1000 + 33 * k, ROOM if beside == 'the background' else NOTHING, (1, 3))
        if k % 10 == 0:
            assert told(c) == 0, k
    o.step(1000 + 33 * 20, NOTHING, (1, 3))
    assert told(o) == 2                                         # the original's own answer to such a record

def test_it_does_too_when_the_middle_was_silent_before():
    c = follow_arm.Choice('neon')
    records(c, n=20), records(c, n=40, start=1660, blank=True)
    c.step(3000, NOTHING, (1, 3))
    assert told(c) == 0

@pytest.mark.parametrize('what', ['lost', 'never measured', 'in the middle', 'another press', 'not sure'])
def test_else_it_does_not(what):
    c = follow_arm.Choice('neon')
    records(c, n=20, blank=what == 'never measured')
    side = (6, 3) if what == 'in the middle' else (1, 3)
    if what == 'another press':
        c.press(2990)
    c.sure = what != 'not sure'
    for k in range(60, 110):
        c.step(1000 + 33 * k, NOTHING, side, lost=what == 'lost')
    assert told(c) == 2

@pytest.mark.parametrize('beside', ['the background', 'nothing', 'the subject'])
def test_at_the_side_a_burst_neither_scans_nor_measures_twice(beside):
    both, t = Both(), 1000
    for k in range(15):
        both(t := t + 33, scene((6, 3)), (6, 3))
    both.python.mode = both.arm.mode = pc.BURST
    for k in range(40):                                         # 10 s
        points = ROOM if beside == 'the background' else scene((2, 3)) if beside == 'the subject' else NOTHING
        r = both(t := t + 240, points, (2, 3))
        assert both.arm.uses_phase and both.arm.once and abs(r.output - 2000) <= pc.DEPTH, k
    for k in range(3):
        r = both(t := t + 240, scene((5, 3)), (5, 3))
    assert both.arm.uses_phase and r.valid and r.ok == 1

# --- the focus is on the subject, or the lens goes back to it, or the camera may search: never blocked, never on the background ---

SILENT = {p: (2, 0) if max(abs(p[0] - 6), abs(p[1] - 3)) <= 1 else v for p, v in ROOM.items()}
SUBJECT, BEHIND = 2000, 1400

class Course:
    """Records with the subject at 2000 and the background at 1400; the lens is where the record before sent it. `on`: the camera's result is "in focus"."""
    optics = staticmethod(lambda sent: sent)                                # where the lens is read when it was sent there
    def __init__(s, kind='neon', middle=20):
        s.c, s.t = pc.Choice(prevention=guard.Wait()) if kind == 'python' else follow_arm.Choice(kind), 1000
        for _ in range(middle):
            s(33, scene((6, 3)), (6, 3))

    def __call__(s, ms, points, f, mode=pc.MODE, lost=False, sure=True, n=1, told=True, frame=None, at=None):
        """told: the follower has a result for it; else the record has its last one, or one of a `frame` nobody knows. at: the record's own time, if not now."""
        for _ in range(n):
            s.t += ms
            s.last_told = s.t if told else s.last_told
            s.c.mode, s.c.sure, s.c.of_frame = mode, sure if told else None, None if told else frame or s.last_told
            if s.c.prevention:
                s.c.prevention.lost, s.c.prevention.sure_of_it, s.c.prevention.follows = lost, sure and not lost and not frame, told
            s.lens = int(s.optics(s.c.last.output if s.c.last else SUBJECT))
            s.r, s.center = s.c.step(s.t if at is None else at, points, f, lost=lost, lens=s.lens), s.c.args[1]
            s.on = s.now
        return s

    def pictures(s, ms, sure=True, n=1):
        """Results of the follower without any record."""
        for _ in range(n):
            s.t += ms
            s.last_told = s.t
            s.c.prevention.tell(s.t) if s.c.prevention else s.c.tell(s.t, sure)

    @property
    def now(s): return s.c.in_focus if s.c.prevention else told(s.c) == 0

    @property
    def scans(s): return not s.c.uses_phase or not 3 <= s.center[0] <= 9

    @property
    def subject(s): return abs(s.lens - SUBJECT) <= 3 * pc.DEPTH and abs(s.r.output - SUBJECT) <= 3 * pc.DEPTH

@pytest.mark.parametrize('beside', ['the background', 'nothing'])
@pytest.mark.parametrize('what', ['lost', 'not sure'])
@pytest.mark.parametrize('n', [25, 29, 31, 45, 90])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_found_again_at_the_side_it_is_in_focus_again(kind, n, what, beside):
    points = ROOM if beside == 'the background' else NOTHING
    c = Course(kind)(33, points, (1, 3), n=10)
    assert c.on
    c(33, points, (1, 3), lost=what == 'lost', sure=what != 'not sure', n=n)
    assert n < 60 or not c.on
    c(33, points, (1, 3), n=3)
    assert c.on and c.subject and not c.scans

@pytest.mark.parametrize('n', [2, 3, 4, 6])
@pytest.mark.parametrize('where', ['at the side', 'in the middle', 'found, silent'])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_after_a_burst_on_the_background_the_lens_goes_back(kind, where, n):
    c = Course(kind)
    if where == 'at the side':
        c(33, ROOM, (1, 3), n=10)(240, ROOM, (1, 3), pc.BURST, n=2)(240, ROOM, (1, 3), pc.BURST, lost=True, n=n)
    else:
        c(240, scene((6, 3)), (6, 3), pc.BURST, n=2)
        c(240, ROOM if where == 'in the middle' else SILENT, (4, 3) if where == 'in the middle' else (6, 3), pc.BURST, lost=where == 'in the middle', n=n)
    went = abs(c.r.output - BEHIND) <= pc.DEPTH
    assert n < 3 or went                                                    # the original took it, for want of anything else
    c(240, ROOM, (1, 3), pc.BURST)
    assert c.on == (not went) and c.r.output == SUBJECT
    for mode, ms in (pc.BURST, 240), (pc.MODE, 33):
        for _ in range(10):
            c(ms, ROOM, (1, 3), mode)
            assert c.on and c.subject and not c.scans

@pytest.mark.parametrize('gap', [300, 600, 900, 1100])
@pytest.mark.parametrize('after', [pc.MODE, pc.BURST])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_after_a_request_of_another_way_to_focus_the_lens_goes_back(kind, after, gap):
    c = Course(kind)(33, ROOM, (1, 3), n=10)(gap, ROOM, (1, 3), 0)
    assert abs(c.r.output - BEHIND) <= pc.DEPTH
    c(70, ROOM, (1, 3), after)
    assert not c.on and c.r.output == SUBJECT
    for _ in range(40):
        c(33, NOTHING, (1, 3), after)
        assert c.on and c.subject and not c.scans

# --- the request of kind 9, between the pictures of a quick burst: its lens goes where the sensor stage's own pick says ---

BACK = 0, 1390                                                              # that pick: the background

def between(c, ms, f=(1, 3), points=ROOM, lens=None, kind=pc.BETWEEN, **kw):
    """One such record; what the pick is after it, None: as the sensor stage has it. The lens goes there."""
    python = c.c.prevention
    if python:
        python.between = kind == pc.BETWEEN
    else:
        c.c.request(kind)
        c.c.e.uc.mem_write(c.c.PICK, struct.pack('<Ih', *BACK))
    optics, c.optics = c.optics, c.optics if lens is None else lambda _: lens
    c(ms, points, f, 0, **kw)
    c.optics = optics
    if python:
        return python.pick
    at = struct.unpack('<Ih', c.c.e.uc.mem_read(c.c.PICK, 6))
    c.c.request(8)
    return None if at == BACK else at[1] if at[0] == 0 else at

@pytest.mark.parametrize('points', [ROOM, NOTHING])
@pytest.mark.parametrize('side', [0, 2, 10, 12])
@pytest.mark.parametrize('kind', ['python', 'plain', 'neon'])
def test_between_the_pictures_of_a_quick_burst_the_focus_stays_at_the_side(kind, side, points):
    c = Course(kind)(33, points, (side, 3), n=10)
    for ms in 600, 300, 300, 300, 900:
        assert between(c, ms, (side, 3), points) == SUBJECT
        assert c.on and c.subject and not c.scans
    c(33, points, (side, 3), n=5)
    assert c.on and c.subject

@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_also_when_it_got_there_between_the_pictures(kind):
    assert between(Course(kind), 600) == SUBJECT

@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_with_the_lens_on_its_way_it_is_sent_there_and_not_in_focus(kind):
    c = Course(kind)(33, ROOM, (1, 3), n=10)
    assert between(c, 100, lens=BEHIND) == SUBJECT and not c.on

@pytest.mark.parametrize('what', ['middle', 'lost', 'not sure for long', 'nothing known', 'another request', 'after another way to focus', 'after the middle', 'a stuck lens'])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_else_the_pick_is_the_sensor_stage_s(kind, what):
    c, f, more = Course(kind, middle=0 if what == 'nothing known' else 20), (6, 3) if what == 'middle' else (1, 3), {}
    c(33, NOTHING, (1, 3), n=10)
    if what == 'lost':
        more = dict(lost=True)
    if what == 'not sure for long':
        c(33, NOTHING, (1, 3), sure=False, n=70)
        more = dict(sure=False)
    if what == 'another request':
        more = dict(kind=0)
    if what == 'after another way to focus':                                # single AF is no new press for the follower
        between(c, 300, kind=0)
    if what == 'after the middle':                                          # the original has focused there, and nobody knows on what
        between(c, 300, (6, 3), scene((6, 3)))
    if what == 'a stuck lens':
        for _ in range(4):
            between(c, 300, lens=BEHIND)
        more = dict(lens=BEHIND)
    assert between(c, 300, f, NOTHING, **more) is None

@pytest.mark.parametrize('f, known', [((6, 3), True), ((1, 3), False)])
def test_there_nothing_at_all_is_changed(f, known):
    """In the middle, or with nothing held, the record is the original's, byte for byte."""
    o, c = pc.Choice(), follow_arm.Choice('neon')
    records(o, blank=not known), records(c, blank=not known)
    c.request(pc.BETWEEN)
    for x in o, c:
        x.mode = 0
        x.e.uc.mem_write(c.PICK, struct.pack('<Ih', *BACK))
        x.step(1900, scene(f), f, lens=2000)
    assert o.e.uc.mem_read(o.record(), 0x159c) == c.e.uc.mem_read(c.record(), 0x159c)
    assert struct.unpack('<Ih', c.e.uc.mem_read(c.PICK, 6)) == BACK

def test_the_way_to_the_lens_s_own_units_is_the_original_s():
    """The same function with the same arguments as at 0x1770dc8 for the records of half press."""
    c, got = Course(), []
    e = c.c.e
    def convert(_):
        sp = e.uc.reg_read(A.UC_ARM_REG_SP)
        got.append(tuple(e.uc.reg_read(A.UC_ARM_REG_R0 + k) for k in range(4)) + struct.unpack('<3I', e.uc.mem_read(sp, 12)))
        return 4321
    c(33, ROOM, (1, 3), n=3)
    e.stubs[follow_arm.IN_LENS_UNITS] = convert, ''
    e.write(0x1d02f69, 'B', 1)
    c.c.request(pc.BETWEEN)
    c.c.mode = 0
    c.c.tell(c.t + 300, True)
    e.call(c.c.ENTRY)
    r = c.c.record()
    e.write(r + 4, 'B', 0), e.write(r + 0x22, 'h', 7), e.write(r + 0x20, 'B', 5)
    e.call(c.c.ENTRY)
    assert got[-1] == (SUBJECT, 7, 0, 5, 0, 1, 1) and struct.unpack('<Ih', e.uc.mem_read(c.c.PICK, 6)) == (0, 4321)

@pytest.mark.parametrize('mine', [True, False])
def test_the_lens_s_offset_is_not_added_a_second_time(mine):
    """The result of a record of kind 0 asks for it to be added (+0x1ac, 0x1772834); the subject's distance has it already."""
    c = Course()(33, ROOM, (1, 3), n=5)
    between(c, 300, (1, 3) if mine else (6, 3))
    e, at = c.c.e, c.c.ROOM
    c.now
    e.uc.mem_write(at, bytes(0x1ac) + b'\x0f')
    e.call(c.c.sym['on_result'], at)
    assert e.read(at + 0x1ac, 'B') == (0 if mine else 0xf)

@pytest.mark.parametrize('kind', ['python', 'neon'])
@pytest.mark.parametrize('mode', [pc.MODE, pc.BURST, 0])
def test_the_window_stays_where_phase_detection_is_for_every_request(kind, mode):
    """Also for that of kind 9 in a quick burst, whose record has kind 0: with the window outside it would scan the whole range."""
    c = Course(kind)(33, ROOM, (1, 3), n=5)
    c.c.mode = mode
    assert [c.c.centre((x, 3))[0] for x in (0, 1, 6, 11, 12)] == [3, 3, 6, 9, 9]

@pytest.mark.parametrize('start', [(3, 3), (4, 3)])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_what_was_measured_far_beside_it_is_not_the_subject(kind, start):
    c = Course(kind, middle=0)(33, {p: (0, BEHIND) if 5 <= p[0] <= 9 and abs(p[0] - start[0]) > 1 else (2, 0) for p in pc.POINTS}, start, n=8)
    for _ in range(60):
        c(33, NOTHING, (1, 3))
        assert not c.on
    assert c.scans

@pytest.mark.parametrize('points', [NOTHING, ROOM])
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_a_distance_held_by_the_original_is_not_a_reading(kind, points):
    """+0x1571 is 1 also in its states 1 and 2, in which it holds on to a distance that it does not believe."""
    c = Course(kind)(33, ROOM, (1, 3), 0)
    for _ in range(3):                                                      # the lens stays behind, whatever is asked for
        c.c.mode, c.t = pc.MODE, c.t + 33
        c.c.step(c.t, points, (1, 3), lens=BEHIND)
        c.c.e.write(c.c.record() + 0x1571, 'B', 1)
        assert not c.now

@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_a_lens_that_does_not_come_back_ends_the_hold(kind):
    c = Course(kind)(33, ROOM, (1, 3), 0)
    for _ in range(120):
        c.t += 33
        c.c.mode = pc.MODE
        r = c.c.step(c.t, NOTHING, (1, 3), lens=BEHIND)
        assert not c.now
    assert not c.c.uses_phase

@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_a_scan_in_the_middle_ends_the_old_distance(kind):
    c = Course(kind)
    c(33, NOTHING, (6, 3), n=120)
    assert c.scans
    c(33, NOTHING, (1, 3), n=3)
    assert c.scans and not c.on

def test_the_window_is_the_original_s_when_no_records_come_any_more():
    c = Course().c
    for t in range(1700, 9000, 100):
        c.tell(t, True)
    assert [k for k in range(13) if not forbidden(c, k)] == list(INSIDE)

@pytest.mark.parametrize('seed', range(12))
@pytest.mark.parametrize('kind', ['python', 'neon'])
def test_there_is_always_a_way_out(kind, seed):
    rng, n = np.random.default_rng(seed), {'on': 0, 'scan': 0, 'back': 0}
    for _ in range(3):
        c = Course(kind, middle=int(rng.integers(0, 12)))
        for _ in range(25):
            what = rng.choice(['middle', 'side', 'lost', 'not sure', 'kind 0', 'silent'])
            burst = rng.random() < .4
            f = (int(rng.choice([0, 1, 2, 10, 11, 12])), 3) if what == 'side' or rng.random() < .5 else (int(rng.integers(4, 9)), 3)
            points = scene(f) if what == 'middle' or (what != 'side' and rng.random() < .3) else ROOM if rng.random() < .6 else NOTHING
            if what in ('silent', 'kind 0') and points is ROOM:             # else the background is what a sure follower's point reads
                points = {p: (2, 0) if max(abs(p[0] - f[0]), abs(p[1] - f[1])) <= 1 else v for p, v in ROOM.items()}
            mode, ms = (0, 200) if what == 'kind 0' else (pc.BURST, 240) if burst else (pc.MODE, 33)
            for _ in range(int(rng.integers(1, 4 if what == 'kind 0' else 12 if burst else 90))):
                c(ms, points, f, mode, lost=what == 'lost', sure=what != 'not sure')
            f, points = (int(rng.choice([0, 1, 2, 10, 11, 12])), 3), ROOM if rng.random() < .5 else NOTHING
            if rng.random() < .6:                                           # surely there for 1.5 s
                before = abs(c.r.output - SUBJECT) > 3 * pc.DEPTH
                for _ in range(46):
                    c(33, points, f)
                    assert not c.on or c.subject or c.scans                 # a scan: on a camera there is no such record
                assert c.scans or c.on
                n['on'] += c.on
                n['scan'] += c.scans
                n['back'] += before and c.on
    assert n['on'] > 5, n

# --- a burst or a long exposure: the follower gets no pictures and tells nothing ---

silent = dict(told=False)
both = pytest.mark.parametrize('kind', ['python', 'neon'])
unknown = pytest.mark.parametrize('frame', [None, 77])                      # the record has the follower's last result, or nobody knows what

def held_at_side(kind, points=NOTHING, f=(1, 3)):
    c = Course(kind)(33, points, f, n=10)
    assert c.on and c.subject
    return c

def through(c, *a, **kw):
    n = kw.pop('n', 1)
    for _ in range(n):
        c(*a, **kw)
        assert c.on and c.subject and not c.scans, c.t

@both
@unknown
@pytest.mark.parametrize('frozen', [True, False])                           # the camera makes no new record at the side: it has the time of the last one (emulator)
@pytest.mark.parametrize('points', [ROOM, NOTHING])
@pytest.mark.parametrize('seconds', [1, 3, 20])
def test_the_focus_stays_through_a_slow_burst(kind, frame, frozen, points, seconds):
    c = held_at_side(kind, points)
    through(c, 200, points, (1, 3), pc.BURST, n=5 * seconds, frame=frame, at=c.t if frozen else None, **silent)
    assert between(c, 170, points=points, frame=frame, **silent) == SUBJECT and c.on
    through(c, 50, points, (1, 3), n=20, frame=frame, **silent)
    through(c, 33, points, (1, 3), n=20, sure=False)                        # a fair chance to see it again
    through(c, 33, points, (1, 3), n=30)

@both
def test_also_if_the_follower_goes_on_between_its_pictures(kind):
    c = held_at_side(kind)
    at = c.t
    for _ in range(30):
        c.pictures(33, n=6)
        through(c, 0, NOTHING, (1, 3), pc.BURST, at=at, **silent)
    assert between(c, 170, points=NOTHING) == SUBJECT and c.on
    through(c, 33, NOTHING, (1, 3), n=30)

@both
@unknown
@pytest.mark.parametrize('n', [2, 20])
def test_and_through_a_quick_one(kind, frame, n):
    c = held_at_side(kind)
    for _ in range(n):
        assert between(c, 640, frame=frame, points=NOTHING, **silent) == SUBJECT and c.on
    through(c, 50, NOTHING, (1, 3), n=30, frame=frame, **silent)
    through(c, 33, NOTHING, (1, 3), n=30)

@both
@unknown
@pytest.mark.parametrize('first', ['the follower', 'the record'])
@pytest.mark.parametrize('ms', [1500, 5000, 30000])
def test_and_through_a_long_exposure(kind, frame, first, ms):
    c = held_at_side(kind)
    if first == 'the follower':
        c.pictures(ms)
        through(c, 33, NOTHING, (1, 3), n=20, sure=False)
    else:
        through(c, ms, NOTHING, (1, 3), frame=frame, **silent)
        through(c, 33, NOTHING, (1, 3), n=30, frame=frame, **silent)
    through(c, 33, NOTHING, (1, 3), n=30)

@both
@unknown
@pytest.mark.parametrize('after', ['nothing', 'a burst'])
def test_a_follower_that_never_comes_back_ends_it(kind, frame, after):
    c = held_at_side(kind)
    if after == 'a burst':
        through(c, 200, NOTHING, (1, 3), pc.BURST, n=15, frame=frame, **silent)
    start = c.t
    while not c.scans and c.t < start + 10000:
        c(33, NOTHING, (1, 3), frame=frame, **silent)
    assert 1900 < c.t - start < 2200

@both
def test_one_that_does_not_see_it_again_ends_it_too(kind):
    c = held_at_side(kind)
    through(c, 200, NOTHING, (1, 3), pc.BURST, n=15, **silent)
    start = c.t
    while not c.scans and c.t < start + 10000:
        c(33, NOTHING, (1, 3), sure=False)
    assert 2600 < c.t - start < 3200                                        # as without a silence: 2 s, of which that was a quarter, and 1 s more

@both
@unknown
def test_in_focus_only_with_the_lens_there_and_a_follower_that_was_sure(kind, frame):
    c, optics = held_at_side(kind), Course.optics
    for mode, ms in (pc.BURST, 200), (pc.MODE, 33):
        c.optics = lambda sent: BEHIND
        c(ms, NOTHING, (1, 3), mode, frame=frame, **silent)
        assert not c.on and c.r.output == SUBJECT
        c.optics = optics
        c(ms, NOTHING, (1, 3), mode, frame=frame, **silent)
        assert c.on
    c = held_at_side(kind)(33, NOTHING, (1, 3), sure=False, n=36)
    for _ in range(10):
        c(200, NOTHING, (1, 3), pc.BURST, sure=False, frame=frame, **silent)
        assert not c.on and c.subject and not c.scans

@pytest.mark.parametrize('what', ['press', 'stopped', 'middle', 'area'])
def test_in_the_silence_too_it_ends_at_once(what):
    c = held_at_side('neon')
    through(c, 200, NOTHING, (1, 3), pc.BURST, n=15, **silent)
    if what == 'press':
        c.c.shared('pressed', c.t << 1 | 1)
    elif what == 'stopped':
        c.c.shared('active', 0)
    f = (6, 3) if what == 'middle' else (1, 3)
    if what == 'area':
        area, pc.AREA_MODE = pc.AREA_MODE, 2
        try: c(33, ROOM, f, **silent)
        finally: pc.AREA_MODE = area
    else:
        c(33, ROOM, f, **silent)
    assert not c.c.refused and c.c.shared('held') == 0
    if what != 'middle':
        assert not forbidden(c.c, 6) and forbidden(c.c, 1)

# --- the goal is what the subject's own point read, not where the original was on its way to ---

DEPTH = pc.DEPTH
both_kinds = pytest.mark.parametrize('kind', ['python', 'neon'])

@both_kinds
@pytest.mark.parametrize('jump', [-15, -8, 8, 15])
def test_after_a_jump_in_distance_it_is_held_at_what_was_read(kind, jump):
    for n in range(1, 24):
        c, d = Course(kind), SUBJECT + jump * DEPTH
        c(33, scene((5, 3), d), (5, 3), n=n)(33, ROOM, (1, 3), n=40)
        off = abs(c.lens - d) if n > 7 else min(abs(c.lens - d), abs(c.lens - SUBJECT))        # before that it is not believed
        assert c.on and off <= DEPTH, n

@both_kinds
@pytest.mark.parametrize('speed', [-40, -20, 20, 40])
@pytest.mark.parametrize('mode, ms', [(pc.MODE, 33), (pc.BURST, 125)])
def test_a_subject_moving_in_depth_is_held_where_it_was_read_last(kind, speed, mode, ms):
    c, d = Course(kind), SUBJECT
    for _ in range(800 // ms):
        d += speed * DEPTH * ms / 1000
        c(ms, scene((5, 3), int(d)), (5, 3), mode)
    c(33, ROOM, (1, 3), n=40)
    assert c.on and abs(c.lens - d) <= DEPTH

@both_kinds
@pytest.mark.parametrize('n', [1, 2, 3, 4, 6])
@pytest.mark.parametrize('before', ['lost in a burst', 'kind 9'])
def test_found_after_the_background_it_is_held_at_what_was_read(kind, before, n):
    c = Course(kind)
    if before == 'kind 9':
        c(300, ROOM, (4, 3), 0)
    else:
        c(240, scene((6, 3)), (6, 3), pc.BURST, n=2)(240, ROOM, (4, 3), pc.BURST, lost=True, n=4)
    c(240, scene((4, 3)), (4, 3), pc.BURST, n=n)(33, ROOM, (1, 3), n=40)
    assert c.on and abs(c.lens - SUBJECT) <= DEPTH

@both_kinds
@pytest.mark.parametrize('step', [.2, .5, 1])
def test_what_is_read_beside_it_at_the_side_does_not_lead_the_focus_away(kind, step):
    c, wall = Course(kind)(33, scene((3, 3)), (3, 3), n=10), SUBJECT
    for k in range(150):
        wall = max(wall - step * DEPTH, SUBJECT - 15 * DEPTH)
        c(33, {p: (0, int(wall)) if 3 <= p[0] <= 9 else (2, 0) for p in pc.POINTS}, (2, 3))
        assert abs(c.r.output - SUBJECT) <= 3 * DEPTH and not c.scans
    assert c.on

@both_kinds
@pytest.mark.parametrize('period', [1, 2, 5, 8])
def test_a_stuck_lens_is_given_up_also_when_the_subject_goes_over_the_border(kind, period):
    c = Course(kind)(33, NOTHING, (2, 3), n=5)
    c.optics = lambda sent: BEHIND
    for k in range(120):
        c(33, NOTHING, (2 + k // period % 2, 3))
        if c.scans:
            break
        assert k < 75
    assert k > 25

@both_kinds
@pytest.mark.parametrize('off', [-9, -5, 5, 9])
def test_a_lens_that_reads_a_little_off_has_arrived_when_it_stands_still(kind, off):
    c = Course(kind)
    c.optics = lambda sent: sent + off * DEPTH
    c(33, ROOM, (1, 3), n=10)
    assert not c.on                                                         # it may be on its way
    c(33, ROOM, (1, 3), n=10)
    for _ in range(100):
        assert c.on and not c.scans
        c(33, ROOM, (1, 3))
    c.optics = lambda sent: BEHIND                                          # moved by something else
    assert not c(33, ROOM, (1, 3)).on

@both_kinds
def test_far_off_it_has_not_arrived(kind):
    c = Course(kind)
    c.optics = lambda sent: sent + 12 * DEPTH
    for _ in range(80):
        assert not c(33, NOTHING, (1, 3)).on
    assert c.scans

@both_kinds
def test_on_a_background_not_far_behind_it_has_not_arrived_before_it_was_sent_back(kind):
    near = {p: (0, SUBJECT - 8 * DEPTH) if v[0] == 0 else v for p, v in ROOM.items()}
    c = Course(kind)(33, near, (1, 3), n=30)(300, near, (1, 3), 0, n=4)(33, near, (1, 3))
    assert not c.on and c.r.output == SUBJECT
    assert c(33, near, (1, 3)).on

@pytest.mark.parametrize('says', [1, 2])
def test_what_is_shown_is_what_the_release_goes_by(says):
    c = Course()
    c(33, NOTHING, (1, 3)) if says == 1 else c(33, ROOM, (1, 3), 0)(33, NOTHING, (1, 3))
    got, at = [], c.c.ROOM
    c.c.e.stubs[follow_arm.PUBLISH] = lambda r: got.append((c.c.e.read(r + 2, 'B'), c.c.e.read(r + 3, 'B'))) or 0, ''
    c.c.e.write(at, 'I', 0x01010000)
    c.c.e.call(c.c.sym['on_result'], at)
    assert got == [(0, 0) if says == 1 else (2, 2)]
