"""The search that goes where the size says at once (ultratrack/docs/study/focus-pulse.md; ultratrack/follow/ built with STRAIGHT): ultratrack/follow/wait.c against class Straight of ultratrack/sim/short_search.py. Needs ultratrack/follow/build.sh."""
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A
import point_choice as pc, tracker
from short_search import AHEAD, HALF_PRESS, LOOK, NO_MORE, ONE_WAY, SEARCH, STAY, Straight
from test_both_ways import BUMP, COARSE, DULL, NONE, RISING, SHARP, Ways, at, by_chance
from test_focus_side import NOTHING, ROOM, SUBJECT, scene
from test_short_search import DEPTH, FUJI, LIMITS, OFFSET, PLAN, WHOLE, exact_simulator
from test_wait_arm import same_leftovers

HERE, STEP = SUBJECT + OFFSET, 327 // 4
UP = (DULL, DULL * 5 // 4, SHARP, DULL)                             # the own point gets sharper from the first picture on, and has its peak on the way
NEARER, FARTHER = (DULL, DULL, SHARP), (SHARP, DULL, DULL)
BEST_HERE, FLAT = (DULL, SHARP, DULL), (DULL, DULL, DULL)
PASSED = (SHARP, SHARP * 3 // 4, DULL, DULL)                        # the peak was at the first picture, or before it

class Ahead(Ways):
    reference, build = Straight, 'straight'
    def __init__(s, *a, infinity=None, **kw):
        super().__init__(*a, **kw)
        s.wait.INFINITY = s.wait.infinity if infinity is None else infinity
        s.arm.infinity(s.wait.INFINITY)
        s(33, scene((6, 3)), (6, 3))                                # the lens is asked when there are readings

    def new_press(s):
        old = s.wait
        super().new_press()
        s.wait.INFINITY, s.wait.changed = old.INFINITY, old.changed

    def ask(s, mine=True, depths=0):
        """depths: how far it has moved by its size; larger is nearer."""
        s.changed = round(depths * s.depth * 512 / 3 / max(s.wait.goal - s.wait.INFINITY, 1)) if depths else 0
        s.wait.changed = s.changed
        s.arm.shared('changed', s.changed & 0xffffffff)
        super().ask(mine)

    def ahead(s, depths):
        """Asked, and the scan that way has begun."""
        s.ask(depths=depths), s(33)
        assert s.wait.wish and s.centre()[0] == 2
        p = s.plan()
        assert s.wait.scan == AHEAD and s.centre()[0] == 3
        return p

    def tried(s, points=NONE, contrasts=(UP,) * 25, places=(0, 2.5, 5, 7.5)):
        """That scan is over. The next plan."""
        s.pictures_of(contrasts, places)
        s.wait.points = points
        for c in s.python, s.arm:
            c.candidates = points
            for k, (kind, place) in enumerate(points):
                c.e.write(c.record() + 0xdc + 20 * k, 'B', kind), c.e.write(c.record() + 0xde + 20 * k, 'h', place)
        s.lens = s.arm.e.read(PLAN + 0xa, 'h') - OFFSET
        e, r = s.arm.e, s.arm.record()
        was = {at: e.read(r + at, 'H') for at in (0x22, 0x30)}                  # the camera fills these in after the last plan: nothing may be made of them
        for at in was:
            e.write(r + at, 'H', 0xffff)
        p = s.plan(ONE_WAY, WHOLE)
        for at, v in was.items():
            e.write(r + at, 'H', v)
        return p

@pytest.fixture
def held():
    return Ahead()(33, n=10)

@pytest.mark.parametrize('depths, reach', [(4, 10), (-4, 10), (5, 10), (-7, 12), (9, 14), (-14, 19), (18, 20), (-30, 20)])
def test_it_goes_where_the_size_says_and_not_to_the_other_side(held, depths, reach):
    p = held.ahead(depths)
    side = 1 if depths > 0 else -1
    assert (p.kind, p.start, p.step) == (ONE_WAY, HERE, side * STEP) and abs((p.end - HERE) * side - reach * DEPTH) <= DEPTH // 5
    assert held.tried(at(depths, depths - 6)).kind == NO_MORE and held.wait.scan == SEARCH
    held.over(at(depths, depths - 6))
    assert abs(held.r.output - SUBJECT - depths * DEPTH) <= 1
    held.rest(held.r.output)
    assert held.wait.searched == 1

@pytest.mark.parametrize('depths', [0, 2, -2])
def test_a_change_that_says_little_and_the_look_comes_first(held, depths):
    held.ask(depths=depths), held(33), held.centre()
    p = held.plan()
    assert held.wait.scan == LOOK and (p.start, p.end) == (HERE - 3 * STEP // 2, HERE + 3 * STEP // 2)
    held.seen(FARTHER), held.over(at(-5, -11))
    held.rest(SUBJECT - 5 * DEPTH)

@pytest.mark.parametrize('infinity', [SUBJECT, SUBJECT + 100])
def test_a_lens_that_does_not_say_its_way(infinity):
    held = Ahead(infinity=infinity)(33, n=10)
    held.ask(depths=5), held(33), held.centre(), held.plan()
    assert held.wait.scan == LOOK

@pytest.mark.parametrize('side', [1, -1])
def test_the_size_was_wrong_and_the_other_side_is_found(held, side):
    held.ahead(5 * side)
    p = held.tried()
    assert held.wait.scan == LOOK and (p.start, p.end, p.step) == (HERE - 3 * STEP // 2, HERE + 3 * STEP // 2, STEP)
    p = held.seen(FARTHER if side > 0 else NEARER)
    assert held.wait.scan == SEARCH and (p.start, p.end) == (HERE, HERE - side * 10 * DEPTH)
    held.over(at(-5 * side, -5 * side - 6))
    held.rest(SUBJECT - 5 * side * DEPTH)
    assert held.wait.searched == 1

@pytest.mark.parametrize('contrasts', [(BUMP,) * 25, (RISING,) * 25, ((DULL * 2, DULL, SHARP * 2, DULL),) * 25, ((DULL, DULL * 109 // 100, SHARP, DULL),) * 25, ((0, 0, 0, 0),) * 25])
def test_a_place_only_if_it_got_sharper_from_the_start_and_fell(held, contrasts):
    held.ahead(5)
    assert held.tried(at(5, -1), contrasts).kind == ONE_WAY and held.wait.scan == LOOK

def test_two_pictures_say_nothing(held):
    held.ahead(5)
    assert held.tried(at(5, -1), ((DULL, SHARP),) * 25, (0, 2.5)).kind == ONE_WAY

@pytest.mark.parametrize('side', [1, -1])
def test_never_twice_the_same_way(held, side):
    held.ahead(5 * side), held.tried()
    assert held.seen(NEARER if side > 0 else FARTHER).kind == NO_MORE
    held.over(at(5 * side))
    held.rest(SUBJECT)

def test_the_goal_is_the_old_one_until_the_record_is_there(held):
    """The scan has found it, but then the follower is not sure."""
    held.ahead(5), held.tried(at(5, -1))
    held.over(at(5, -1), sure=False)
    assert held.r.output == SUBJECT

@pytest.mark.parametrize('side', [1, -1])
@pytest.mark.parametrize('first', [PASSED, (SHARP, SHARP, DULL, DULL)])
def test_so_near_that_the_scan_began_beyond_it(held, side, first):
    """The look says the side that was tried: there it is, at most a picture away. Once more that way, from a picture before the old place on."""
    held.ahead(5 * side), held.tried(contrasts=(first,) * 25)
    p = held.seen(NEARER if side > 0 else FARTHER)
    assert held.wait.scan == SEARCH and (p.kind, p.start, p.end, p.step) == (ONE_WAY, HERE - side * STEP, HERE + side * 10 * DEPTH, side * STEP)
    held.over(at(2 * side, -6))
    assert abs(held.r.output - SUBJECT - 2 * side * DEPTH) <= 1
    held.rest(held.r.output)
    assert held.wait.searched == 1 and held.wait.tries == 0

def test_so_near_and_no_place_is_forgotten_after_one(held):
    assert [nothing(held, NEARER, first=PASSED) for _ in range(3)] == [1, 2, 3]

@pytest.mark.parametrize('end', [0, 1])
def test_so_near_and_at_the_end_of_the_range(held, end):
    """The way is cut off."""
    side = 1 if end else -1
    held.ask(depths=5 * side), held(33), held.centre()
    held.lens = LIMITS[end] - side * 2 * STEP - OFFSET
    held.plan(), held.tried(contrasts=(PASSED,) * 25)
    p = held.seen(NEARER if side > 0 else FARTHER)
    assert p.kind == ONE_WAY and abs(p.end - LIMITS[end]) <= 1

def nothing(s, look, depths=5, first=UP):
    s.t += 3000
    s.wait.record = s.wait.clock
    s(33)
    s.ahead(depths), s.tried(contrasts=(first,) * 25), s.seen(look), s.over()
    s.rest(SUBJECT)
    return s.wait.searched

def test_nothing_found_and_the_change_is_not_forgotten_but_not_for_ever(held):
    assert [nothing(held, FLAT) for _ in range(7)] == [0, 0, 1, 1, 1, 2, 2]

def test_sharpest_where_it_was_ends_it(held):
    assert [nothing(held, look) for look in (BEST_HERE, FLAT, BEST_HERE, FLAT, FLAT, FLAT)] == [1, 1, 2, 2, 2, 3]

@pytest.mark.parametrize('noise', [.01, .02, .03])
@pytest.mark.parametrize('first', [UP, FLAT + (DULL,)])
def test_noise_alone_is_not_sharpest_where_it_was(held, noise, first):
    """A subject without contrast, or far out of focus: the three pictures differ by chance, and the middle one is best in one of three."""
    rng = np.random.default_rng(1)
    noisy = lambda c: tuple(int(v) for v in c * rng.normal(1, noise, len(c)))
    assert [nothing(held, noisy(FLAT), first=noisy(first)) for _ in range(12)] == [k // 3 for k in range(1, 13)]

@pytest.mark.parametrize('look, first, ends', [((DULL, DULL * 109 // 100, DULL), UP, 0), ((DULL, DULL * 112 // 100, DULL), UP, 1), ((DULL, DULL * 112 // 100, DULL * 105 // 100), UP, 0),
                                               ((DULL, DULL * 112 // 100, DULL * 112 // 100), PASSED, 1), ((DULL * 112 // 100, DULL * 112 // 100, DULL), PASSED, 1), (FLAT, PASSED, 0),
                                               ((DULL, DULL * 109 // 100, DULL), PASSED, 0), ((0, 0, 0), PASSED, 0)])
def test_how_clearly_it_was_sharpest_there(held, look, first, ends):
    """By a tenth against both sides. Or against one, neither side better, if the scan that way only got less sharp: then it is between two of the look's pictures."""
    assert nothing(held, look, first=first) == ends

def test_measured_again_in_the_middle_and_the_count_begins_anew(held):
    assert nothing(held, FLAT) == 0 and nothing(held, FLAT) == 0 and held.wait.tries == 2
    held(33, scene((6, 3)), (6, 3), n=10)
    assert held.wait.tries == 0
    held(33, n=10)
    assert [nothing(held, FLAT) for _ in range(3)] == [0, 0, 1]

@pytest.mark.parametrize('ms, moved', [(1300, True), (300, False)])
def test_a_gap_after_which_the_size_has_moved_the_goal(held, ms, moved):
    """No search: after more than a second at the side without a record the goal goes where the other measure of the size says. The change is in it then: the follower looks anew, and only once the lens is there."""
    size_is(held, 5120)
    held(ms)
    assert (held.wait.goal > SUBJECT + 5 * DEPTH) == moved == (not held.wait.held)
    if moved:
        held(33, n=3, lens=SUBJECT)         # the lens is still at the old place
        assert not held.wait.held
        held.rest(held.wait.goal)
    else:
        held(33, n=10)
    assert held.wait.held and held.wait.searched == moved

def size_is(s, size):
    s.wait.size = size
    s.arm.shared('size', size)

def test_a_search_so_slow_that_the_size_has_moved_the_goal(held):
    """Nothing was found, but after more than a second at the side without a record the goal is put where the other measure of the size says: the change is in it then, and is not asked for a second time."""
    held.ahead(5), held.tried(), held.seen(FLAT)
    size_is(held, 5120)
    held.over(ms=1300)
    assert held.r.output > SUBJECT + 5 * DEPTH
    held.rest(held.r.output)
    assert held.wait.searched == 1 and held.wait.tries == 0

def test_a_place_begins_the_count_anew(held):
    assert nothing(held, FLAT) == 0 and nothing(held, FLAT) == 0
    held.t += 3000
    held.ahead(4), held.tried(at(4, -2)), held.over(at(4, -2))
    held.rest(SUBJECT + 4 * DEPTH)
    assert held.wait.searched == 1 and held.wait.tries == 0

@pytest.mark.parametrize('side, end', [(1, 1), (-1, 0)])
def test_at_the_end_of_the_range(held, side, end):
    held.ask(depths=5 * side), held(33), held.centre()
    held.lens = LIMITS[end] - OFFSET
    p = held.plan()
    assert abs(p.end - LIMITS[end]) <= 1 and held.wait.scan == AHEAD
    held.tried()
    assert held.seen(FARTHER if side > 0 else NEARER).kind == NO_MORE                                       # as today: the look was cut off

@pytest.mark.parametrize('unit', ['fine', 'coarse'])
def test_any_lens(unit):
    s = Ahead(**(COARSE if unit == 'coarse' else {}))(33, n=10)
    s.ahead(6), s.tried(at(6, 0, depth=s.depth)), s.over(at(6, 0, depth=s.depth))
    assert abs(s.r.output - SUBJECT - 6 * s.depth) <= 1

@pytest.mark.parametrize('seed', range(6))
def test_any_order_of_things(seed):
    """As in test_both_ways.py: everything at random, and always the same as the reference."""
    rng = np.random.default_rng(seed)
    s, n = Ahead(depth=int(rng.choice([5, 12, 40, 111]))), {AHEAD: 0, LOOK: 0, STAY: 0, SEARCH: 0, 'found': 0, 'ahead': 0}
    for c in s.python, s.arm:
        same_leftovers(c)
        c.e.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.mem_write(tracker.STACK, bytes(uc.reg_read(A.UC_ARM_REG_SP) - tracker.STACK)), begin=c.ENTRY, end=c.ENTRY)
    f, sure, lost, dark, told = (1, 3), 1., False, False, True
    def points():
        base = 0 if s.wait.goal is None else s.wait.goal
        return NONE if rng.random() < .2 else [(int(rng.random() < .8), base + round(v * s.depth)) for v in rng.choice([-7, -3, 4], 25) + rng.normal(0, .4, 25)]
    for k in range(3500):
        if rng.random() < .05:
            f = (int(rng.choice([1, 11])) if rng.random() < .7 else int(rng.integers(0, 13)), int(rng.integers(1, 6)))
        if rng.random() < .05:
            sure, lost = rng.choice([1., 1., .7, 0.]), rng.random() < .2
        if rng.random() < .03 or s.wait.scan:
            dark = rng.random() < (.7 if s.wait.scan else .2)
        if rng.random() < (.03 if told else .06):
            told = not told
        if rng.random() < .3:
            s.wait.changed = int(rng.integers(-60, 110)) if rng.random() < .8 else 0
            s.arm.shared('changed', s.wait.changed & 0xffffffff)
            Ways.ask(s, rng.random() < .9)
        if rng.random() < .01:
            size_is(s, int(rng.choice([3300, 4096, 4096, 4700, 5120, 6000])))
        if rng.random() < .004:
            s.t += 1300                                                         # longer than anything holds without a record
        if rng.random() < .01:
            s.t += 200
            s.new_press()
            f, dark, lost, sure, told = (6, 3), False, False, 1., True
            s(33, scene(f), f, n=12)
        mode = pc.MODE if rng.random() < .93 else int(rng.choice([pc.BURST, 0]))
        s.request(HALF_PRESS if mode == pc.MODE else 9)
        seen = scene(f, SUBJECT if s.wait.goal is None else s.wait.goal) if 3 <= f[0] <= 9 and rng.random() < .8 else ROOM if rng.random() < .3 else NOTHING
        where, now = s.centre(f), dict(sure=rng.random() < sure, lost=lost, told=told)
        if 3 <= where[0] <= 9 and not dark:
            s(int(rng.integers(20, 60)), seen, f, mode, **now)
            continue
        goal = s.wait.goal
        s.plan(fuji=FUJI if rng.random() < .5 else WHOLE)
        if s.wait.scan:
            n[s.wait.scan] += 1
        if s.wait.scan == AHEAD and rng.random() < .9:
            s.tried(points(), **(by_chance(rng) if rng.random() < .3 else dict(contrasts=(PASSED,) * 25) if rng.random() < .4 else {}))
            n['ahead'] += s.wait.scan == SEARCH
        if s.wait.scan == LOOK and rng.random() < .9:
            s.seen([FARTHER, NEARER, (SHARP, SHARP, DULL), BEST_HERE, FLAT][rng.integers(5)] + (DULL,), int(rng.choice([2, 3, 4], p=(.1, .5, .4))))
            n[SEARCH] += s.wait.scan == SEARCH
        if rng.random() < .15:                                                  # broken off
            s.t += 100
            continue
        search, ran = s.wait.scan == SEARCH, rng.random() < .8
        s.over(points(), int(rng.integers(100, 400)), f, ran=ran, **by_chance(rng), **now)
        n['found'] += search and s.wait.goal != goal
    assert min(n.values()) > 0, n
