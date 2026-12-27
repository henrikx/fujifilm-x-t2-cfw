"""The short contrast search at the side: ultratrack/follow/wait.c against ultratrack/sim/short_search.py, record by record and plan by plan, and what comes out of
it. The original's own functions around it run where they can; its plan of a scan, the lens and its range are given. Needs ultratrack/follow/build.sh."""
import os, struct, sys
import numpy as np
import pytest
import fast
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A
import follow_arm, point_choice as pc, tracker
from short_search import HALF_PRESS, NEW, NO_MORE, ONE_WAY, SEARCH, STAY, Plan, Search
from test_focus_side import BEHIND, NOTHING, ROOM, SUBJECT, WHY, forbidden, scene
from test_wait_arm import same_leftovers

MAKE, LENS, SLOWEST, RANGE, MOVEMENT = 0x1808f58, 0xd489e8, 0xd1d608, 0x180119c, 0x18013a4
SCAN, KINDS, PRESENT, NEXT = 0x1c27840, 0x1d20c84, 0x1b1d78c, 0x1c27830
BEFORE, PLAN, SIZE = 0x3e000000, 0x3e001000, 0x1ac
LIMITS, SLOW = (173, 9827), 500
FUJI = Plan(ONE_WAY, 5367, 173, -327, 32766, 3277, 817)             # as seen in the emulator
WHOLE = Plan(12, 0, 9827, 327, 32766, 3277, 817)
FIRST = 7, 12                                                       # kinds of a record by contrast: the first request of a press, the later ones
DEPTH, OFFSET = pc.DEPTH, 30                                        # the lens's own units are the record's and so much

class Both:
    """The same press for the reference and for the C code."""
    drive = 1                                   # how the lens is driven, +0 of a plan. 1: the number of pictures doesn't limit it
    reference, build = Search, 'near'
    def __init__(s, kind=None, depth=DEPTH, middle=15):
        kind = kind or s.build
        s.python = pc.Choice(prevention=s.reference(), depth=depth)
        s.arm, s.t, s.lens, s.depth = follow_arm.Choice(kind, depth=depth), 10000, SUBJECT, depth
        e = s.arm.e
        e.uc.mem_map(BEFORE, 0x2000)
        e.stubs.update({MAKE: (s.make, ''), LENS: (lambda _: s.lens + OFFSET, ''), SLOWEST: (SLOW, ''), RANGE: (s.range, ''), MOVEMENT: (s.movement, '')})
        for at in MAKE, LENS, SLOWEST, RANGE, MOVEMENT:
            e.stub(at)
        e.write(PRESENT, 'B', 3), e.write(SCAN, 'I', BEFORE)
        s.arm.press(s.t)
        s.request(HALF_PRESS)
        for _ in range(middle):
            s(33, scene((6, 3)), (6, 3))

    @property
    def wait(s): return s.python.prevention

    # --- what the original gives ---
    def arg(s, n): return s.arm.e.uc.reg_read(A.UC_ARM_REG_R0 + n)

    def make(s, _):
        p = s.fuji
        s.arm.e.uc.mem_write(PLAN, bytes(SIZE))
        for off, f, v in ((0, 'B', s.drive), (0xc, 'h', 1328 if s.drive == 1 else abs(p.end - p.start) // max(abs(p.step), 1)), (1, 'B', p.kind), (4, 'h', 7), (6, 'h', p.start), (8, 'h', p.start), (0xa, 'h', p.end), (0xe, 'h', p.step), (0x10, 'I', p.speed), (0x14, 'H', p.step_10),
                          (0x16, 'H', p.step_depths), (0x170, 'B', 1), *((0x1c + 4 * k, 'I', p.speed) for k in range(3))):
            s.arm.e.write(PLAN + off, f, v)
        return 0

    def range(s, _):
        for at in s.arg(1), s.arg(2):
            s.arm.e.write(at, 'h', min(max(s.arm.e.read(at, 'h'), LIMITS[0]), LIMITS[1]))
        return 0

    def movement(s, p):
        s.moved = p, s.arg(1)
        return 0

    # --- what happens ---
    def request(s, kind):
        s.wait.kind = s.kind = kind
        s.arm.e.write(KINDS + 0x2c * 3, 'B', kind)

    def new_press(s):
        s.arm.press(s.t)
        count, kind = s.wait.count, s.wait.kind
        s.python.prevention = s.reference(count)
        s.wait.searched, s.wait.kind = s.arm.shared('searched'), kind

    def ask(s, mine=True):
        s.wait.ask(mine)
        s.arm.shared('asked', s.arm.shared('pressed') if mine else 1235)
        s.arm.shared('asked_count', s.wait.count)

    def __call__(s, ms, points=NOTHING, f=(1, 3), mode=pc.MODE, sure=True, lost=False, lens=None, peak=None, n=1, told=True):
        for _ in range(n):
            s.t += ms
            s.lens = s.lens if lens is None else lens
            s.wait.lost, s.wait.sure_of_it, s.wait.follows, s.arm.sure = lost, sure and not lost and told, told, sure if told else None
            s.python.of_frame = s.arm.of_frame = None if told else 77           # nobody knows of such a frame
            r, pick = [], (2, -1)
            s.arm.e.uc.mem_write(s.arm.PICK, struct.pack('<Ih', *pick))
            for c in s.python, s.arm:
                c.mode = mode
                r.append(c.step(s.t, points, f, lost=lost, lens=s.lens, peak=peak))
            a, s.r, s.place = s.arm, r[1], r[1].output + OFFSET
            assert struct.unpack('<Ih', a.e.uc.mem_read(a.PICK, 6)) == (pick if s.wait.pick is None else (0, s.wait.pick)), s.t
            s.on = s.result()
            assert (s.python.uses_phase, s.python.in_focus, r[0].output) == (a.uses_phase, s.on, r[1].output), s.t
            assert a.shared('held') == s.wait.held * a.shared('pressed') and a.shared('searched') == s.wait.searched, s.t
            assert a.e.read(NEXT, 'B') == s.wait.phase_next, s.t
            s.lens = s.r.output if mode <= pc.MODE or s.wait.scan else s.lens
        return s

    def result(s):
        """on_result: is it in focus?"""
        a, e = s.arm, s.arm.e
        e.write(NEXT, 'B', 0)
        if follow_arm.PUBLISH not in e.stubs:
            e.stubs[follow_arm.PUBLISH] = 0, ''
            e.stub(follow_arm.PUBLISH)
        e.write(a.ROOM, 'I', (0 if a.ok else 2) << 16), e.write(a.ROOM + 4, 'h', s.place)
        e.call(a.sym['on_result'], a.ROOM)
        return e.read(a.ROOM + 2, 'B') == 0

    def centre(s, f=(1, 3)):
        c = [c.centre(f) for c in (s.python, s.arm)]
        assert c[0] == c[1]
        return c[1]

    def plan(s, before=NEW, fuji=FUJI):
        e, s.fuji, s.moved = s.arm.e, fuji, None
        e.write(BEFORE + 1, 'B', before)
        e.call(s.arm.sym['on_plan'], BEFORE, PLAN)
        g = lambda off, f: e.read(PLAN + off, f)
        want = s.wait.on_plan(before, fuji, s.lens + OFFSET, s.place, SLOW, LIMITS)
        got = Plan(g(1, 'B'), g(8, 'h'), g(0xa, 'h'), g(0xe, 'h'), g(0x10, 'I'), g(0x14, 'H'), g(0x16, 'H'))
        assert got == want
        if want is not fuji and want.kind != NO_MORE:
            assert (g(4, 'h'), g(6, 'h'), g(2, 'B'), g(3, 'B'), g(0x170, 'B')) == (0, got.start, got.step < 0, got.step < 0, 0)
            assert g(0xc, 'h') == (-(-abs(got.end - got.start) // abs(got.step)) if s.drive != 1 else 1328)       # as 0x1806708 counts them
            assert [g(0x1c + 4 * k, 'I') for k in range(3)] == [got.speed] * 3 and s.moved == (PLAN, got.speed)
        return got

    def scan(s, peak=None, ms=150, f=(1, 3), kind=12, **kw):
        """The scan that was planned last is over. peak: a real one, or what is wrong with it."""
        e, real = s.arm.e, peak if isinstance(peak, int) else None
        e.write(BEFORE + 0x8c, 'B', 2 if peak == 'none' else 0)
        e.write(BEFORE + 0x160, 'B', {'edge': 0, 'odd': 2}.get(peak, real is not None))
        s.lens = e.read(PLAN + 0xa, 'h') - OFFSET
        assert s.plan(ONE_WAY, WHOLE).kind == (NO_MORE if s.wait.scan else WHOLE.kind)
        s.wait.peak = real
        return s(ms, NOTHING, f, kind, peak=1111 if real is None else real, **kw)

    def asked(s):
        s.ask()
        return s(33)

    def search(s):
        """Asked, and begun."""
        s.ask()
        s(33)
        assert s.wait.wish and s.centre()[0] == 2
        p = s.plan()
        assert s.wait.scan == SEARCH and s.centre()[0] == 3
        return p

    def rest(s, goal, n=30):
        """It goes on as before a search: phase detection, held at the goal, in focus after at most one more record."""
        s(33)
        assert s.r.output == goal
        for _ in range(n):
            s(33)
            assert s.on and s.r.output == goal and s.wait.held and s.python.uses_phase and s.centre()[0] == 3 and not s.wait.scan
        return s

@pytest.fixture(autouse=True, scope='module')
def exact_simulator(fast_simulator):
    """Unicorn runs whole blocks of instructions in the fast version, and after some thousand records of mixed kinds both sides then got other distances from the original
    than when it counts instructions, not always the same ones."""
    fast.disable()

@pytest.fixture
def held():
    s = Both()
    return s(33, n=10)

def test_it_goes_nearer_and_not_far(held):
    p = held.search()
    assert (p.kind, p.start, p.end) == (ONE_WAY, SUBJECT + OFFSET, SUBJECT + OFFSET + 10 * DEPTH) and p.step == 327 // 4 and p.step_depths == 817 // 4

@pytest.mark.parametrize('drive', [0, 2])
def test_a_lens_that_counts_the_pictures(held, drive):
    held.drive = drive
    held.search()                               # Both.plan() looks at them
    held.scan('none')
    held.lens += 100
    held.plan()

def test_never_farther(held):
    """The background is in the window too: a wrong ask took the focus from a subject that had not moved to what was 6 or 8 depths of field behind it, and called that in focus
    (ultratrack/emulator/ours_short_search.py wall)."""
    held.wait.count += 1
    held.arm.shared('asked', held.arm.shared('pressed') ^ 1), held.arm.shared('asked_count', held.wait.count)
    held(33)
    assert held.centre()[0] == 3 and held.plan() == FUJI
    held.rest(SUBJECT)

@pytest.mark.parametrize('steps, speed, parts', [(817, 32766, 4), (250, 10000, 1), (251, 10000, 2), (0, 10000, 1), (2000, 10 * SLOW, 8), (2500, 3 * SLOW, 3), (817, SLOW, 1), (817, SLOW - 1, 1)])
def test_a_step_is_small_enough_if_the_lens_can_go_so_slowly(held, steps, speed, parts):
    held.asked()
    p = held.plan(fuji=Plan(12, 0, 9827, 300, speed, 3000, steps))
    assert (p.speed, p.step, p.step_depths) == (speed // parts, 300 // parts, steps // parts)

def test_a_peak_is_the_new_distance(held):
    held.search()
    held.scan(goal := SUBJECT + 5 * DEPTH)
    assert not held.on and held.r.output == goal and held.wait.phase_next
    held.rest(goal)
    d = held(33, scene((6, 3), goal), (6, 3), n=3).r.output                     # back in the middle that is where it goes on, without a jump
    assert abs(d - goal) <= DEPTH

@pytest.mark.parametrize('peak', ['none', 'edge', 'odd'])
def test_without_one_the_old_distance_stays(held, peak):
    held.search()
    held.scan(peak)
    assert not held.on and held.r.output == SUBJECT and held.wait.phase_next
    held.rest(SUBJECT)

def test_a_search_that_the_original_did_not_begin_finds_nothing(held):
    """By contrast it leaves the scan out when the picture is as sharp as before, with a plan all the same. Then there is no address of a scan (0x1c27840 is 0)."""
    held.search()
    held.arm.e.write(SCAN, 'I', 0)
    held.wait.peak = None
    held(150, NOTHING, mode=12, peak=1111)
    assert held.r.output == SUBJECT and held.wait.phase_next
    held.rest(SUBJECT)

@pytest.mark.parametrize('what', ['lost', 'not sure'])
def test_a_peak_does_not_count_when_the_subject_is_not_seen(held, what):
    held.search()
    held.scan(SUBJECT + 200, lost=what == 'lost', sure=what == 'lost')
    assert held.wait.goal == SUBJECT == held.r.output

def test_everything_after_it_is_as_without_it():
    """With a search that found nothing, and without one: the same records from the second one on."""
    a, b, rng = Both(), Both(), np.random.default_rng(3)
    a(33, n=10), b(33, n=10)
    a.search()
    a.scan('none')
    a(33), b(183), b(33), b(33)
    for k in range(200):
        f = (int(rng.integers(0, 13)), 3)
        points, lost = scene(f) if rng.random() < .5 else ROOM, rng.random() < .2
        a(33, points, f, lost=lost), b(33, points, f, lost=lost)
        assert abs(a.r.output - b.r.output) < DEPTH / 4 and (a.on, a.python.uses_phase) == (b.on, b.python.uses_phase), k     # the original filters over its last records

@pytest.mark.parametrize('kind', FIRST)
@pytest.mark.parametrize('peak', [SUBJECT + 200, 'none'])
def test_nothing_in_the_record_of_a_search_forbids_phase_detection_afterwards(held, kind, peak):
    """The original looks at the record before as well; the window is the only thing against it, while the search is on its way."""
    assert not forbidden(held.arm, 1) and (before := held.arm.e.read(WHY, 'B')) in (0, 3)     # 3: a lens without the data for it, as here
    held.asked()
    assert forbidden(held.arm, 1)
    held.plan(), held.scan(peak, kind=kind)
    assert not forbidden(held.arm, 1) and held.arm.e.read(WHY, 'B') == before

# --- when it does not begin ---

@pytest.mark.parametrize('what', ['in the middle', 'another press', 'burst', 'not sure', 'lost', 'lens elsewhere', 'movie', 'kind 0', 'never measured'])
def test_an_ask_that_can_not_be_taken_is_dropped(what):
    s = Both(middle=0 if what == 'never measured' else 15)
    s(33, n=10)
    s.ask(mine=what != 'another press')
    if what == 'movie':
        s.arm.e.write(follow_arm.MOVIE_VIEW, 'B', 1)
        s.wait.goal, s.wait.told = None, False                                  # there it is the original alone
    s(33, ROOM if what == 'in the middle' else NOTHING, (6, 3) if what == 'in the middle' else (1, 3), pc.BURST if what == 'burst' else 0 if what == 'kind 0' else pc.MODE,
      what != 'not sure', what == 'lost', BEHIND if what == 'lens elsewhere' else None)
    assert s.plan() == FUJI
    s(33, n=5)                                                                  # nor is it kept
    assert s.plan() == FUJI and s.arm.shared('searched') == 0                   # the follower keeps the size it knows, and asks again

@pytest.mark.parametrize('kind', [0, 9])
def test_the_picture_goes_first(held, kind):
    """The full press comes between the record and the request: that one is for the picture."""
    held.asked()
    held.request(kind)
    assert held.centre()[0] == 3 and held.plan() == FUJI
    held.request(HALF_PRESS)
    assert held.centre()[0] == 3 and held.plan() == FUJI

def test_only_the_very_next_request_begins_it(held):
    held.asked()(33)
    assert held.wait.searched == 0 and held.centre()[0] == 3 and held.plan() == FUJI

def test_three_seconds_from_one_to_the_next(held):
    held.search(), held.scan('none')
    begun = held.wait.last
    while held.t < 20000:
        held.asked()
        if held.wait.wish:
            break
        assert held.wait.searched == 1
    assert 3000 <= held.t - begun < 3000 + 34

def test_two_asks_are_one_search(held):
    held.search()
    held.ask()
    held.scan(SUBJECT + 200)
    held.rest(SUBJECT + 200)
    assert held.wait.searched == 1

# --- when it is broken off ---

@pytest.mark.parametrize('when', ['asked', 'begun', 'over'])
@pytest.mark.parametrize('middle', [False, True])
def test_a_new_press_is_the_original_s(held, when, middle):
    held.asked() if when == 'asked' else held.search()
    if when == 'over':
        held.scan(SUBJECT + 200)
    held.t += 100
    held.new_press()
    assert held.centre() == (2, 3) and held.plan() == FUJI and held.plan(ONE_WAY, WHOLE) == WHOLE
    f = (6, 3) if middle else (1, 3)
    held(33, scene(f, 2600), f, 7, peak=2600)                                   # its first request by contrast
    held(33, scene(f, 2600), f, n=30)
    assert (not middle or abs(held.r.output - 2600) <= DEPTH)

def test_broken_off_within_the_press_the_lens_goes_back(held):
    """A full press ends the scan; no record of it comes."""
    held.search()
    held.lens = SUBJECT + 5 * DEPTH
    held(300)
    assert not held.on and held.r.output == SUBJECT
    held.rest(SUBJECT)
    assert held.wait.searched == 0

@pytest.mark.parametrize('kind', [0, 1, 9])
@pytest.mark.parametrize('window', [False, True])
@pytest.mark.parametrize('begun', [False, True])
def test_nothing_of_it_is_left_for_another_way_to_focus(held, kind, window, begun):
    """AF-ON let go in the middle of the search, no record of it comes. Then the camera is turned to AF-S, where a press is no new one for the follower: the lens went to
    the old subject's distance."""
    held.search() if begun else held.asked()
    held.lens = 700
    held.request(kind)
    if window:
        held.centre((6, 3))
    assert held.plan(fuji=WHOLE) == WHOLE and held.plan(ONE_WAY, FUJI) == FUJI
    held.request(HALF_PRESS)
    assert held.centre()[0] == 3 and held.plan() == FUJI

# --- when the follower may take the subject's size: only once the lens has been at the subject's distance ---

def test_the_size_is_not_taken_while_the_lens_is_on_its_way(held):
    held.request(9)
    held(200, ROOM, (6, 3), 0)                                                  # the subject was in the middle then: the original's own focus
    held.request(HALF_PRESS)
    for lens, there in (BEHIND, False), (SUBJECT - 5 * DEPTH, False), (SUBJECT - DEPTH, True), (SUBJECT, True), (SUBJECT + 5 * DEPTH, True):
        held(33, ROOM, lens=lens)
        assert bool(held.arm.shared('held')) == there, lens

@pytest.mark.parametrize('n', [1, 4])
def test_it_stays_the_same_size_through_a_quick_burst(held, n):
    held.request(9)
    for _ in range(n):
        held(300, ROOM, mode=0)
        assert held.arm.shared('held') and held.on
    held.request(HALF_PRESS)
    held.rest(SUBJECT)

# --- when it is counted: the follower takes its new look at the subject then ---

@pytest.mark.parametrize('peak', [SUBJECT + 200, 'none'])
def test_it_is_over_when_the_lens_is_back(held, peak):
    held.search()
    held.scan(peak)
    goal, far = held.r.output, SUBJECT + 400
    for lens, over in (far, 0), (goal + 2 * DEPTH, 0), (goal + DEPTH, 1), (goal, 1):
        held(33, lens=lens)
        assert held.arm.shared('searched') == over

def test_or_after_a_second(held):
    held.search()
    begun = held.wait.last
    held.scan('none')
    while not held.arm.shared('searched'):
        assert held.t - begun <= 1000
        held(33, lens=SUBJECT + 2 * DEPTH)
    assert held.t - begun > 1000

# --- phase detection does not come back: the lens stays, as long as the focus is held ---

def stays(s, ms=150, **kw):
    """One more request by contrast. False: the original scans."""
    lens = s.lens
    p = s.plan()
    if p == FUJI:
        return False
    assert p.kind == ONE_WAY and s.wait.scan == STAY and abs(p.end - p.start) <= max(abs(s.wait.goal - lens), 1) and p.end != p.start
    s.scan('none', ms, **kw)
    return True

def test_the_guard_lasts_as_long_as_the_hold_and_does_not_block_the_shutter(held):
    held.search()
    held.scan(goal := SUBJECT + 5 * DEPTH)
    for k in range(60):                                                         # 9 s
        assert stays(held) and held.on and held.r.output == goal and held.wait.phase_next
    held.ask()                                                                  # by contrast it searches again just as well
    assert stays(held) and held.wait.wish
    p = held.plan()
    assert held.wait.scan == SEARCH and p.end - p.start == 10 * DEPTH

@pytest.mark.parametrize('what, most', [('lost', 1150), ('not sure', 3150), ('stuck', 1300)])
def test_it_ends_with_the_hold(held, what, most):
    held.search()
    held.scan('none')
    for _ in range(4):
        assert stays(held)
    start = held.t
    while held.t < start + 10000:
        if what == 'stuck':
            held.lens = BEHIND
            p = held.plan()
            if p == FUJI: break
            held.scan('none', lens=BEHIND)
        elif not stays(held, lost=what == 'lost', sure=what != 'not sure'):
            break
        assert held.r.output == SUBJECT
        assert held.t - start < 1000 or not held.on
    assert held.t - start <= most + 150

def test_a_follower_that_stopped_ends_it(held):
    held.search()
    held.scan('none')
    a = held.arm
    a.sure = None                                                               # tells nothing any more
    for k in range(20):
        a.mode, held.fuji = 12, FUJI
        a.e.write(BEFORE + 1, 'B', NEW)
        a.e.call(a.sym['on_plan'], BEFORE, PLAN)
        if a.e.read(PLAN + 0xa, 'h') == FUJI.end:
            break
        a.step(held.t + 150 * (k + 1), NOTHING, (1, 3), lens=SUBJECT)
    assert 12 <= k <= 16                                                        # 2 s

# --- anything odd ---

def test_at_the_end_of_the_range_the_lens_still_goes_somewhere(held):
    held.asked()
    held.lens = LIMITS[1] - OFFSET
    p = held.plan()
    assert (p.start, p.end) == (LIMITS[1], LIMITS[1] - 1)

def test_a_plan_without_a_scan_is_left_alone(held):
    held.asked()
    nothing = Plan(NO_MORE, 0, 0, 0, 0)
    assert held.plan(fuji=nothing) == nothing and held.plan(ONE_WAY, WHOLE) == WHOLE

@pytest.mark.parametrize('kind, seed', [('near', k) for k in range(8)] + [('near-plain', 3)])
def test_any_order_of_things(kind, seed):
    """Everything at random, and always the same as the reference: records, plans, windows, what is told to the follower."""
    rng = np.random.default_rng(seed)
    s, n = Both(kind, depth=int(rng.choice([12, 40, 111]))), {SEARCH: 0, STAY: 0, 'found': 0, 'back': 0}
    for c in s.python, s.arm:                                                   # nor may they differ where the original reads what it never wrote
        same_leftovers(c)
        c.e.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.mem_write(tracker.STACK, bytes(uc.reg_read(A.UC_ARM_REG_SP) - tracker.STACK)), begin=c.ENTRY, end=c.ENTRY)
    f, sure, lost, dark, told = (1, 3), 1., False, False, True
    for k in range(1500):
        if rng.random() < .05:
            f = (int(rng.choice([1, 11])) if rng.random() < .7 else int(rng.integers(0, 13)), 3)
        if rng.random() < .05:
            sure, lost = rng.choice([1., 1., .7, 0.]), rng.random() < .2
        if rng.random() < .03 or s.wait.scan == SEARCH:
            dark = rng.random() < (.5 if s.wait.scan else .2)
        if rng.random() < (.03 if told else .06):
            told = not told
        if rng.random() < .3:
            s.ask(rng.random() < .9)
        if rng.random() < .01:
            s.t += 200
            s.new_press()
            f, dark, lost, sure, told = (6, 3), False, False, 1., True
            s(33, scene(f), f, n=12)
        mode = pc.MODE if rng.random() < .93 else int(rng.choice([pc.BURST, 0]))
        s.request(HALF_PRESS if mode == pc.MODE else 9)
        points = scene(f, SUBJECT if s.wait.goal is None else s.wait.goal) if 3 <= f[0] <= 9 and rng.random() < .8 else ROOM if rng.random() < .3 else NOTHING
        at, now = s.centre(f), dict(sure=rng.random() < sure, lost=lost, told=told)
        if 3 <= at[0] <= 9 and not dark:                                        # phase detection
            s(int(rng.integers(20, 60)), points, f, mode, **now)
            continue
        goal = s.wait.goal
        p = s.plan(fuji=FUJI if rng.random() < .5 else WHOLE)
        if s.wait.scan:
            n[s.wait.scan] += 1
            assert p.kind == ONE_WAY and abs(p.end - p.start) <= max(10 * s.depth, abs(goal - s.lens)) + 1
        if rng.random() < .15:                                                  # broken off
            s.t += 100
            continue
        search = s.wait.scan == SEARCH
        s.scan(rng.choice(['none', 'edge', 'odd']) if rng.random() < .4 else int(s.lens + rng.integers(-5, 6) * s.depth), int(rng.integers(100, 400)), f, 12, **now)
        n['found'] += search and s.wait.goal != goal
        n['back'] += s.wait.phase_next
    assert n[SEARCH] > 5 and n['found'] and n['back'] > 5, n

def test_the_units_fit_at_every_aperture():
    """The original's own ways between the lens's units and the record's (0xd1f0b0: where the best focus is moves with the aperture) and its depth of field (0xd1e4a4),
    with a made-up lens (emulator/lens.py) whose best focus moves by up to 90 units. What we count in one unit and use in the other: 10 depths of field of way. The peak
    comes to us in the record's units and the place to go to in the lens's, both from the original."""
    sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'emulator'))
    import lens
    c, at = pc.Choice(), tracker.STACK + tracker.STACK_LEN - 0x100
    e = c.e
    for a, v in (lens.table() | {0x270c: b'\x0a', 0xdd42: bytes([1]) * 0x15 + bytes([5]) * 0x15 + bytes([9]) * 0x15 + bytes([10]) * 0x15}).items():
        e.uc.mem_write(tracker.BLOB + 0x1a0000 + a, v if isinstance(v, bytes) else struct.pack(f'<{len(v)}H', *v))
    signed = lambda v: (v & 0xffff ^ 0x8000) - 0x8000
    def convert(x, a, b):
        e.uc.mem_write(at, struct.pack('<3I', 0, 0, 1))
        return signed(e.call(0xd1f0b0, x, 0, a, b))
    moved, depths = set(), []
    for f in range(19):
        depths.append(depth := e.call(0xd1e4a4, 0, f, 100))
        for x in range(700, 9000, 370):
            r = convert(x, f, 0)
            moved.add(r - x)
            assert abs(convert(r, 0, f) - x) <= 1
            assert abs(convert(x + 10 * depth, f, 0) - r - 10 * depth) <= depth
    assert max(map(abs, moved)) > 60 and depths == sorted(depths) and depths[-1] > 5 * depths[0], (moved, depths)
