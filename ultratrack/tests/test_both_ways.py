"""The search with a look to both sides first: ultratrack/follow/wait.c against class BothSides of ultratrack/sim/short_search.py, and front() and sharper_side() there
against the rules that were frozen (ultratrack/sim/points/rules.py). Needs ultratrack/follow/build.sh."""
import os, struct, sys
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn import arm_const as A
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'sim', 'points'))
import follow_arm, point_choice as pc, rules, tracker
from short_search import HALF_PRESS, LOOK, NEW, NO_MORE, ONE_WAY, SEARCH, STAY, BothSides, Plan, falls, front, sharper_side
from test_focus_side import BEHIND, NOTHING, ROOM, SUBJECT, scene
from test_short_search import BEFORE, DEPTH, FUJI, KINDS, LIMITS, OFFSET, PLAN, PRESENT, SCAN, WHOLE, Both, exact_simulator
from test_wait_arm import same_leftovers

COUNT, LOG, HISTORY, PLACES = 0x17b74a8, 0x1c2794c, 0x3c000000, 0x1cf5b5c
NONE = [(0, 0)] * 25
SHARP, DULL = 20_000_000, 12_000_000
BUMP, RISING = (DULL, DULL, SHARP, DULL), (DULL, DULL + 1, DULL + 2, SHARP)     # of a point, in the pictures of the search

class Ways(Both):
    reference, build = BothSides, 'neon'
    pictures = 3
    def __init__(s, *a, lens=(500, 350), **kw):
        super().__init__(*a, **kw)
        e = s.arm.e
        for x in s.python.e, e:
            x.uc.mem_map(HISTORY, 0x10000)
            x.write(LOG, 'I', HISTORY), x.write(SCAN, 'I', BEFORE)
        x = s.python.e
        x.uc.mem_map(BEFORE, 0x2000)
        x.stubs[follow_arm.IN_LENS_UNITS] = lambda _: x.uc.reg_read(A.UC_ARM_REG_R0), ''             # as follow_arm.py does
        x.stub(follow_arm.IN_LENS_UNITS)
        e.stubs[COUNT] = (lambda _: s.arm.e.write(s.arg(0), 'H', s.pictures) or 0), ''
        e.stub(COUNT)
        s.of_lens(*lens)
        python, arm = s.python.centre, s.arm.centre             # of a record, asked before the follower's next result for both: by contrast the original's tracker goes by it
        def both(f):
            s.window = python(f)
            assert arm(f) == s.window
            return s.window
        s.python.centre, s.arm.centre = both, lambda f: s.window

    def centre(s, f=(1, 3)):
        return s.python.centre(f)

    def request(s, kind):
        super().request(kind)
        s.python.e.write(PRESENT, 'B', 3), s.python.e.write(KINDS + 0x2c * 3, 'B', kind)      # so does the original's tracker, by contrast

    def of_lens(s, infinity, focal, unit=43):
        s.wait.infinity, s.wait.focal, s.wait.unit = infinity, focal, unit
        for x in s.python.e, s.arm.e:
            x.uc.mem_write(tracker.BLOB + pc.SCALE, struct.pack('<H', 1000)), x.uc.mem_write(tracker.BLOB + pc.SENSITIVITY, struct.pack('<11H', *[unit] * 11))
            x.uc.mem_write(tracker.BLOB + 0x1a0317, struct.pack('<h', infinity)), x.uc.mem_write(tracker.BLOB + 0x1a2134, struct.pack('<H', focal))

    def look(s):
        """Asked, and the look has begun."""
        s.ask(), s(33)
        assert s.wait.wish and s.centre()[0] == 2
        p = s.plan()
        assert s.wait.scan == LOOK and s.centre()[0] == 3
        return p

    def seen(s, contrast, pictures=None):
        """The look is over. contrast: of the own point, from farther to nearer; every other block says something else. The next plan."""
        e, s.pictures = s.arm.e, len(contrast) if pictures is None else pictures
        own = 7 * (s.wait.own_point // 5) + s.wait.own_point % 5
        for k in range(49):
            v = contrast if k == own else contrast[::-1]
            e.uc.mem_write(HISTORY + 4 + 0x3f0 * k, struct.pack(f'<{len(v)}I', *v))
        s.wait.contrast = list(contrast[:s.pictures])
        def said(v):                                                            # by the look itself; the original looks at the record before as well
            for c in s.python, s.arm:
                for k in range(25):
                    c.e.write(c.record() + 0xdc + 20 * k, 'B', v)
        said(1)
        s.lens = e.read(PLAN + 0xa, 'h') - OFFSET
        p = s.plan(ONE_WAY, WHOLE)
        if p.kind != NO_MORE:
            assert not any(e.read(s.arm.record() + 0xdc + 20 * k, 'B') for k in range(25))
            said(0)
        return p

    def pictures_of(s, contrasts, places):
        """Of the search: each point's contrast in them, and the lens's place, in depths from any place."""
        e, s.pictures = s.arm.e, len(places)
        for k, v in enumerate(contrasts):
            e.uc.mem_write(HISTORY + 4 + 0x3f0 * (7 * (k // 5) + k % 5), struct.pack(f'<{len(v) + 1}I', *v, 2 ** 32 - 1))      # and the end marker
        s.wait.contrasts, s.wait.places = [tuple(v) for v in contrasts], [round(v * s.depth) for v in places]
        e.uc.mem_write(PLACES, struct.pack(f'<{len(places) + 1}h', *s.wait.places, 0x7fff))

    def over(s, points=NONE, ms=150, f=(1, 3), contrasts=(BUMP,) * 25, places=(0, 2.5, 5, 7.5), ran=True, **kw):
        """The last scan's record is there; with it the original asks for one plan more. ran: else the request has not scanned, no scan is there and the points are an earlier one's."""
        s.pictures_of(contrasts, places)
        s.wait.points = s.python.candidates = s.arm.candidates = points
        s.wait.ran = ran
        if s.wait.scan == SEARCH and ran:
            s.lens = s.arm.e.read(PLAN + 0xa, 'h') - OFFSET
            assert s.plan(ONE_WAY, WHOLE).kind == NO_MORE
        s.python.e.uc.mem_write(BEFORE, bytes(s.arm.e.uc.mem_read(BEFORE, 0x2000)))         # with points that say something the original's tracker looks at the scan
        s.python.e.write(SCAN, 'I', BEFORE * ran), s.arm.e.write(SCAN, 'I', BEFORE * ran)
        s(ms, NOTHING, f, 12, peak=1111, **kw)
        s.python.e.write(SCAN, 'I', BEFORE), s.arm.e.write(SCAN, 'I', BEFORE)
        return s

def at(place, behind=None, columns=(0, 1), rows=(1, 2, 3), depth=DEPTH):
    """The subject in some of the points, and what is behind it in the others, in depths from SUBJECT."""
    d = lambda v: (0, 0) if v is None else (1, SUBJECT + round(v * depth))
    return [d(place if k % 5 in columns and k // 5 in rows else behind) for k in range(25)]

@pytest.fixture
def held():
    s = Ways()
    return s(33, n=10)

@pytest.mark.parametrize('sharp, side', [((DULL, DULL, SHARP), 1), ((SHARP, DULL, DULL), -1)])
def test_a_look_to_both_sides_and_then_on(held, sharp, side):
    p = held.look()
    here, step = SUBJECT + OFFSET, 327 // 4
    assert (p.kind, p.start, p.end, p.step) == (ONE_WAY, here - 3 * step // 2, here + 3 * step // 2, step)
    p = held.seen(sharp)
    assert (p.kind, p.start, p.end, p.step) == (ONE_WAY, here, here + side * 10 * DEPTH, side * step) and held.wait.scan == SEARCH
    held.over(at(side * 5, side * 5 - 6))
    assert held.r.output == SUBJECT + side * 5 * DEPTH and not held.on and held.wait.phase_next
    held.rest(SUBJECT + side * 5 * DEPTH)
    assert held.wait.searched == 1

@pytest.mark.parametrize('contrast, pictures', [((DULL, SHARP, DULL), None), ((SHARP, DULL, SHARP), None), ((DULL, DULL, DULL * 109 // 100), None), ((0, 0, 0), None), ((DULL, DULL, SHARP), 2), ((2 ** 32 - 1,) * 3, None)])
def test_nothing_clear_and_the_lens_goes_back(held, contrast, pictures):
    held.look()
    assert held.seen(contrast, pictures).kind == NO_MORE
    held.over(at(5))                                                            # whatever the look's own evaluation says
    assert held.r.output == SUBJECT and held.wait.phase_next
    held.rest(SUBJECT)
    assert held.wait.searched == 1

@pytest.mark.parametrize('log', [0, 0x11ad8])
def test_no_log_of_the_scans_is_not_read(held, log):
    """Its address was never set, or was made (at + 0x11ad8) from a memory that is not there: a read there stops the camera or says nothing of the contrast."""
    held.look()
    read, uc = [], held.arm.e.uc
    hook = uc.hook_add(UC_HOOK_MEM_READ, lambda uc, access, address, *_: read.append(hex(address)), begin=0, end=0x1ffff)
    held.arm.e.write(LOG, 'I', log)
    assert held.seen((DULL, DULL, DULL)).kind == NO_MORE
    uc.hook_del(hook)
    assert not read
    held.over(at(5))
    held.rest(SUBJECT)

@pytest.mark.parametrize('points', [NONE, at(0, 0), at(-6, -6), at(None, -6), [(1, SUBJECT + 100 * k) for k in range(25)]])
def test_no_place_of_the_subject_s_and_the_lens_goes_back(held, points):
    held.look(), held.seen((SHARP, DULL, DULL))
    held.over(points)
    assert held.r.output == SUBJECT
    held.rest(SUBJECT)

def test_the_background_that_fuji_picks_is_not_taken(held):
    """Not moved, a wrong ask, the look deceived too: the subject has no peak on the way and what is behind it has, 6 depths away, in all other points."""
    held.look(), held.seen((SHARP, DULL, DULL))
    held.over(at(None, -6))
    assert held.r.output == SUBJECT

COARSE = dict(depth=5, lens=(SUBJECT - 313, 350, 344))     # as a 35 mm f/2 has: a depth is 5 units; the subject as far away as with the other
@pytest.mark.parametrize('lens', [dict(lens=(SUBJECT - 2500, 350, 43)), COARSE])
@pytest.mark.parametrize('side', [1, -1])
def test_a_place_is_found_whatever_the_lens_s_unit(lens, side):
    """The subject is 1.1 m away: three columns to each side show it, so the window has no background of its own; four of its five columns say the same."""
    s = Ways(**lens)
    s(33, n=10), s.look(), s.seen((DULL, DULL, SHARP)[::side])
    s.over(at(side * 5, side * 5 - 6, (0, 1, 2, 3), range(5), s.depth))
    assert s.r.output == SUBJECT + side * 5 * s.depth
    s.rest(s.r.output)
    assert s.wait.searched == 1

@pytest.mark.parametrize('unit, depth', [(43, 40), (344, 5), (293, 5), (172, 10)])
def test_the_camera_s_depth_of_field_is_made_with_the_unit(unit, depth):
    """0xd1e4a4, which gives a record its depth: 2 x f-number x 4.3 um / 0xd1e390, the unit's way in the picture. Both are the original's own code here; aperture 6 is f/2."""
    s = Ways()
    e = s.arm.e
    pc.lens_data(e), s.of_lens(500, 350, unit)
    assert e.call(0xd1e390, 0) == unit and e.call(0xd1e4a4, 0, 6, 100) == depth == 2 * 200 * 430 // 100 * 100 // unit // 100

@pytest.mark.parametrize('unit, focal', [(0, 350), (0xffff, 350), (0x8000, 350), (43, 0), (344, 0)])
def test_a_lens_that_does_not_say_how_far_its_unit_goes(unit, focal):
    """Its own column alone shows the subject then: a place that half of the others say as well is none."""
    for columns, taken in (((0, 1, 2, 3), 0), ((1,), 1)):
        s = Ways()
        s(33, n=10), s.of_lens(500, focal, unit), s.look(), s.seen((DULL, DULL, SHARP))
        s.over(at(5, -1, columns, range(5)))
        assert s.r.output == SUBJECT + 5 * DEPTH * taken
    s = Ways()                                          # the own column is not among the others: three of those have a place, another one
    s(33, n=10), s.of_lens(500, focal, unit), s.look(), s.seen((DULL, DULL, SHARP))
    s.over([p if k % 5 == 1 or k in (3, 8, 13) else (0, 0) for k, p in enumerate(at(5, -1, (1,), range(5)))])
    assert s.r.output == SUBJECT + 5 * DEPTH

@pytest.mark.parametrize('when', ['look', 'search'])
def test_points_of_an_earlier_scan_are_no_place(held, when):
    """The request has not scanned (0x1c27840 is 0): its record has the points of the scan before, here of the one that was broken off. Nothing was searched, so it isn't counted."""
    held.look()
    if when == 'search':
        held.seen((DULL, DULL, SHARP))
    held.over(at(5, -1), ran=False)
    assert held.r.output == SUBJECT and held.wait.phase_next
    held.rest(SUBJECT)
    assert held.wait.searched == 0

@pytest.mark.parametrize('f, own', [((1, 3), 10), ((11, 3), 14)])
def test_at_the_very_edge_of_a_square_picture_the_own_point_is_the_nearest(f, own, monkeypatch):
    """1:1: the original keeps the window's centre in columns 4 to 8 (0x17be840), so the follower's point is one beside the window; what was read there was another block's contrast."""
    monkeypatch.setattr(pc, 'window', lambda p: (min(max(p[0], 4), 8), min(max(p[1], 2), 4)))
    monkeypatch.setitem(pc.REQUEST, 0xd24f6c, 1 | 1 << 16)
    s = Ways()
    s(33, f=f, n=10), s.ask(), s(33, f=f)
    assert s.wait.wish and s.centre(f)[0] == {1: 4, 11: 8}[f[0]]
    s.plan()
    assert s.wait.own_point == own and s.seen((DULL, DULL, SHARP)).kind != NO_MORE
    s.over(at(5, None, [own % 5]), f=f)
    assert s.r.output == SUBJECT + 5 * DEPTH

IDLE = (0, 2.5, 5, 7.5, 10, 10, 10.02)          # the lens stands at the end of its way
@pytest.mark.parametrize('contrast, places, taken', [
    (BUMP, IDLE[:4], True), (RISING, IDLE[:4], False), (RISING[::-1], IDLE[:4], False), ((DULL,) * 4, IDLE[:4], False), ((DULL, SHARP, SHARP, SHARP), IDLE[:4], False),
    ((DULL, DULL, DULL, SHARP - 2, SHARP, SHARP - 1, SHARP - 3), IDLE, False), ((DULL, DULL, DULL, SHARP - 2, SHARP - 3, SHARP, SHARP - 1), IDLE, False),
    ((DULL, DULL, DULL, SHARP, SHARP - 1, SHARP - 2, SHARP - 1), IDLE, True), ((DULL, SHARP), IDLE[:2], False), ((SHARP,), IDLE[:1], False), ((), (), False)])
@pytest.mark.parametrize('side', [1, -1])
def test_a_place_that_was_not_seen_to_fall_on_both_sides_is_none(held, side, contrast, places, taken):
    held.look(), held.seen((SHARP, DULL, DULL)[::side])
    held.over(at(-side * 5, -side * 5 - 6), contrasts=[contrast] * 25, places=[-side * v for v in places])
    assert held.r.output == SUBJECT - side * 5 * DEPTH * taken
    held.rest(held.r.output)
    assert held.wait.searched == 1

def test_the_place_s_own_points_must_fall_and_no_other_is_taken():
    """Three points say a place: the middle one is it. Two: both. That the others fall doesn't help, and a place farther away isn't taken instead."""
    for places, rising, taken in (((4.9, 5, 5.1), (1,), None), ((4.9, 5, 5.1), (0, 2), 5), ((4.8, 5.2), (0,), None), ((4.8, 5.2), (1,), None), ((4.8, 5.2), (), 5)):
        s = Ways()
        s(33, n=10), s.look(), s.seen((DULL, DULL, SHARP))
        points = at(None)
        for k in (5, 6, 7, 10, 12): points[k] = 1, SUBJECT                      # two of them about the own point too, farther
        for k, v in zip((10, 11, 12), places): points[k] = 1, SUBJECT + round(v * DEPTH)
        assert s.wait.own_point == 11
        s.over(points, contrasts=[RISING if k - 10 in rising else BUMP for k in range(25)])
        assert s.r.output == SUBJECT + (0 if taken is None else taken * DEPTH), (places, rising)

@pytest.mark.parametrize('what', ['lost', 'not sure'])
def test_a_place_does_not_count_when_the_subject_is_not_seen(held, what):
    held.look(), held.seen((DULL, DULL, SHARP))
    held.over(at(5, -1), lost=what == 'lost', sure=what == 'lost')
    assert held.r.output == SUBJECT

@pytest.mark.parametrize('end', LIMITS)
def test_at_the_end_of_the_range_there_is_no_look_to_both_sides(end):
    s = Ways()
    s(33, n=10)
    s.ask(), s(33)
    s.lens = end - OFFSET
    p = s.plan()
    assert LIMITS[0] <= min(p.start, p.end) and max(p.start, p.end) <= LIMITS[1] and p.start != p.end
    assert s.seen((DULL, DULL, SHARP)).kind == NO_MORE

@pytest.mark.parametrize('when', ['look', 'search'])
def test_broken_off_the_lens_goes_back(held, when):
    """A full press; no record of it comes. Then phase detection again, or, if it is not allowed, a request by contrast that only holds."""
    held.look()
    if when == 'search':
        held.seen((DULL, DULL, SHARP))
    held.lens = SUBJECT + 4 * DEPTH
    p = held.plan()
    assert held.wait.scan == STAY and p.end == SUBJECT + OFFSET
    held(300)
    assert held.r.output == SUBJECT
    held.rest(SUBJECT)

@pytest.mark.parametrize('kind', [0, 1, 9])
@pytest.mark.parametrize('window', [False, True])
@pytest.mark.parametrize('when', ['asked', 'look', 'search'])
def test_nothing_of_it_is_left_for_another_way_to_focus(held, kind, window, when):
    held.asked() if when == 'asked' else held.look()
    if when == 'search':
        held.seen((DULL, DULL, SHARP))
    held.lens = 700
    held.request(kind)
    if window:
        held.centre((6, 3))
    assert held.plan(fuji=WHOLE) == WHOLE and held.plan(ONE_WAY, FUJI) == FUJI
    held.request(HALF_PRESS)
    assert held.centre()[0] == 3 and held.plan() == FUJI

@pytest.mark.parametrize('when', ['asked', 'look', 'search'])
def test_a_new_press_is_the_original_s(held, when):
    held.asked() if when == 'asked' else held.look()
    if when == 'search':
        held.seen((DULL, DULL, SHARP))
    held.t += 100
    held.new_press()
    assert held.centre() == (2, 3) and held.plan() == FUJI and held.plan(ONE_WAY, WHOLE) == WHOLE

def test_without_an_ask_nothing_is_changed(held):
    assert held.plan() == FUJI and held.plan(ONE_WAY, WHOLE) == WHOLE

def by_chance(rng):
    """Pictures of a search: mostly a peak in each point, else anything, the lens at the end of its way in some of the last ones; half of them with a few values only, so that some are alike."""
    if rng.random() < .6:
        return dict(contrasts=[BUMP if rng.random() < .9 else RISING for _ in range(25)])
    n, high = int(rng.integers(1, 8)), 4 if rng.random() < .5 else 2 ** 32 - 1
    return dict(contrasts=[[int(v) for v in rng.integers(0, high, n)] for _ in range(25)], places=np.minimum(2.5 * np.arange(n), rng.choice([5, 10, 30])) + rng.normal(0, .1, n))

@pytest.mark.parametrize('seed', range(4))
def test_any_points_are_the_reference(seed):
    """Points, places, depths and lenses by chance, the own point anywhere."""
    rng = np.random.default_rng(seed)
    s, found = Ways(depth=(depth := int(rng.choice([5, 12, 40, 111])))), 0
    for k in range(60):
        s.of_lens(int(rng.integers(-500, 3000)), int(rng.choice([100, 350, 2000, 65535])), int(rng.choice([43, 344, 344, 1, 32767, 65535, 0], p=[.4, .2, .2, .05, .05, .05, .05])))
        f = (int(rng.choice([0, 1, 2, 10, 11, 12])), int(rng.integers(0, 7)))
        s(33, scene((6, 3)), (6, 3), n=12), s(33, f=f, n=5), s.ask()
        s.t += 3000
        s.wait.record = s.wait.clock
        s(33, f=f)
        if not s.wait.wish:
            s.ask(), s(33, f=f)
        if not s.wait.wish:
            continue
        s.centre(f), s.plan()
        c = [int(v) for v in rng.integers(1, 2 ** int(rng.integers(4, 33)), 3)]
        if s.seen(c).kind == NO_MORE:
            s.over(f=f); continue
        goal, places = s.wait.goal, rng.choice([-8, -6, 0, 4, 5], 25, p=(.2, .3, .1, .2, .2)) + rng.normal(0, rng.choice([.1, .5, 1.5]), 25)
        s.over([(int(rng.random() < .8), goal + round(p * depth)) for p in places], f=f, **by_chance(rng))
        found += s.wait.goal != goal
    assert found > 3

@pytest.mark.parametrize('kind, seed', [('neon', k) for k in range(6)] + [('plain', 3)])
def test_any_order_of_things(kind, seed):
    """As in test_short_search.py: everything at random, and always the same as the reference."""
    rng = np.random.default_rng(seed)
    s, n = Ways(kind, depth=int(rng.choice([5, 12, 40, 111]))), {LOOK: 0, STAY: 0, SEARCH: 0, 'found': 0}
    for c in s.python, s.arm:
        same_leftovers(c)
        c.e.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.mem_write(tracker.STACK, bytes(uc.reg_read(A.UC_ARM_REG_SP) - tracker.STACK)), begin=c.ENTRY, end=c.ENTRY)
    f, sure, lost, dark, told = (1, 3), 1., False, False, True
    for k in range(2500):
        if rng.random() < .05:
            f = (int(rng.choice([1, 11])) if rng.random() < .7 else int(rng.integers(0, 13)), int(rng.integers(1, 6)))
        if rng.random() < .05:
            sure, lost = rng.choice([1., 1., .7, 0.]), rng.random() < .2
        if rng.random() < .03 or s.wait.scan:
            dark = rng.random() < (.7 if s.wait.scan else .2)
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
        where, now = s.centre(f), dict(sure=rng.random() < sure, lost=lost, told=told)
        if 3 <= where[0] <= 9 and not dark:
            s(int(rng.integers(20, 60)), points, f, mode, **now)
            continue
        goal = s.wait.goal
        s.plan(fuji=FUJI if rng.random() < .5 else WHOLE)
        if s.wait.scan:
            n[s.wait.scan] += 1
        if s.wait.scan == LOOK and rng.random() < .9:
            s.seen([(SHARP, DULL, DULL), (DULL, DULL, SHARP), (SHARP, SHARP, DULL)][rng.integers(3)] + (DULL,), int(rng.choice([2, 3, 4], p=(.1, .5, .4))))
            n[SEARCH] += s.wait.scan == SEARCH
        if rng.random() < .15:                                                  # broken off
            s.t += 100
            continue
        search, ran = s.wait.scan == SEARCH, rng.random() < .8
        base = 0 if goal is None else goal
        s.over(NONE if rng.random() < .2 else [(int(rng.random() < .8), base + round(v * s.depth)) for v in rng.choice([-7, -3, 4], 25) + rng.normal(0, .4, 25)], int(rng.integers(100, 400)), f, ran=ran, **by_chance(rng), **now)
        n['found'] += search and s.wait.goal != goal
    assert min(n.values()) > 0, n

# --- the reference and the frozen rules ---

def test_the_rules_are_the_study_s():
    """In depths and floating point there, in whole units here."""
    rng, l, n, sides = np.random.default_rng(1), rules.Limits(), 0, 0
    for _ in range(4000):
        own, d0, depth = int(rng.integers(0, 25)), rng.uniform(.6, 9), 64             # exact in floating point
        places = np.round((rng.choice([-9, -5, 0, 4], 25) + rng.normal(0, rng.choice([.1, .6, 1.5]), 25)) * depth).astype(int)
        points = [(int(rng.random() < .8), int(p)) for p in places]
        q = dict(own=own, d0=d0)
        want = rules.front(q, dict(points=[(k, p / depth) for k, p in points]), l)
        got = front(points, own, depth, .16 * 974 / d0 / 44.8)
        assert (want is None) == (got is None) and (want is None or abs(want * depth - got) < .51)
        n += want is not None
        look = rng.integers(1, 1 << 24, 3)
        sides += abs(side := rules.side(dict(look=look), l))
        assert sharper_side([int(v) for v in look]) == side
    assert 500 < n < 3500 and sides > 500

def test_it_only_refuses():
    """With falls() the place is the rule's or none."""
    rng, n = np.random.default_rng(2), {True: 0, False: 0}
    for _ in range(2000):
        points = [(int(rng.random() < .8), int(p)) for p in rng.choice([-500, 0, 300], 25) + rng.normal(0, 30, 25)]
        own = int(rng.integers(0, 25))
        a, b = front(points, own, 64, 1.), front(points, own, 64, 1., [falls([int(v) for v in rng.integers(0, 9, 4)], [0, 160, 320, 480], 64) for _ in range(25)])
        assert b in (a, None)
        n[a == b] += a is not None
    assert min(n.values()) > 100

def test_half_of_the_subject_s_width_from_the_lens_s_place():
    """columns() against the study's metres, 35 mm, whatever the lens's unit: the same columns but where the two are about to change."""
    for d in np.linspace(.8, 10, 200):
        for unit in 43, 344:
            ways = BothSides()
            ways.unit, ways.goal = unit, 500 + round(35 ** 2 / (1000 * d - 35) / unit * 1e5)
            assert abs(float(ways.columns()) - .16 * 974 / d / 44.8) < .02 + .2 / d ** 2
