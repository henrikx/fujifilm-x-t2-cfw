"""The square's colour in AF-C where the camera measures by contrast, and at the border to it (ultratrack/docs/ultratrack-af-s.md, "The colours"): ultratrack/follow/wait.c as it is in the build with the long file, with
the records, plans and results of test_straight.py. Each step also compares the focusing itself with its reference there, so the colour changes nothing of it.
Seen in use: orange at the side though the focus was right and priority FOCUS took the picture; and orange from column 3 on with a still subject."""
import os
import pytest
import follow_arm
from short_search import HALF_PRESS, NO_MORE, ONE_WAY
from test_focus_side import NOTHING, SUBJECT, scene
from test_short_search import BEFORE, DEPTH, NEW, SCAN, WHOLE, exact_simulator, stays
from test_straight import Ahead, NONE, at

BUILT = os.environ.get('SINGLE_BUILT') or os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'all-locked-long')
if not os.path.exists(os.path.join(BUILT, 'follower.bin')):
    pytest.skip('LONG_FILE=1 all/build.sh locked first', allow_module_level=True)
SCANS, TOLD, FIRST, LATER = 0x1c27847, 0x10c7600, 7, 12                              # bit 0: this request runs a scan; the camera's word for the shutter, 2 in focus, 1 not; kinds of a record by contrast

@pytest.fixture(autouse=True)
def the_long_build(monkeypatch):
    def read(name):
        with open(os.path.join(BUILT, name.replace('long.', 'follower.')), 'rb') as f: return f.read()
    monkeypatch.setattr(follow_arm, 'read', read), monkeypatch.setattr(follow_arm, 'check_build', lambda: None)

class Colour(Ahead):
    build = 'long'
    def __init__(s, *a, **kw):
        s.seen_as = []
        super().__init__(*a, **kw)
        s.arm.e.write(TOLD, 'B', 2)
    @property
    def orange(s): return s.arm.e.call(s.arm.sym['square_orange']) & 0xffffffff
    def __call__(s, ms, *a, n=1, **kw):
        for _ in range(n):
            super().__call__(ms, *a, **kw); s.seen_as.append(s.orange)
        return s
    def plan(s, before=NEW, *a):
        if before == NEW: s.arm.e.write(SCANS, 'B', 3)
        return super().plan(before, *a)
    # ---- by contrast without anything of ours: what the camera decides is the result alone
    def begins(s, scans):
        """A request of Fuji's makes its plan in either case. Without a scan the last result is given again 1 ms later, and there is no record."""
        e = s.arm.e
        e.stubs[0x1808f58] = 0, ''; e.stub(0x1808f58)               # the plan as it is there
        e.write(SCANS, 'B', 2 + scans); e.write(BEFORE + 1, 'B', NEW); e.write(0x3e001001, 'B', ONE_WAY)
        e.call(s.arm.sym['on_plan'], BEFORE, 0x3e001000)
        return s.orange
    def ends(s, good, kind=LATER):
        """The result of a scan, with its record, goes to the camera."""
        e = s.arm.e
        s(33, NOTHING, (1, 3), kind)
        e.write(s.arm.ROOM, 'I', (0 if good else 2) << 16); e.call(s.arm.sym['on_result'], s.arm.ROOM)
        assert e.read(s.arm.ROOM + 2, 'B') == (0 if good else 2)    # what the shutter gets is the camera's own
        e.write(TOLD, 'B', 2 if good else 1)
        return s.orange

def middle(): return Colour()

def test_from_the_middle_to_column_3_and_still_there():
    """His film: from the middle to x = 180 of 640 in about a second, then still for two."""
    s = middle(); assert not s.orange; s.seen_as.clear()
    for f in (5, 3), (5, 3), (4, 3), (4, 3), (4, 3): s(33, scene(f), f, n=6)
    s(33, scene((3, 3)), (3, 3), n=60); assert not any(s.seen_as)
def test_to_the_side_at_the_same_distance():
    s = middle(); s.seen_as.clear()
    for x in 5, 4, 3: s(33, scene((x, 3)), (x, 3), n=6)
    for x in 2, 1, 0, 1: s(33, NOTHING, (x, 3), n=20)
    assert not any(s.seen_as)
@pytest.mark.parametrize('off', (1, 5))
def test_orange_at_the_border_is_green_again_at_the_side(off):
    """Two records far off just before it: nothing is measured out there, but the lens is where it should be, and the camera is told so."""
    s = middle(); far = scene((3, 3)); s(33, far, (3, 3), lens=SUBJECT - 5 * DEPTH, n=2); assert s.orange
    s(33, NOTHING, (1, 3), lens=SUBJECT, n=off); assert s.on and not s.orange
def test_at_the_side_it_goes_by_what_the_shutter_gets():
    s = middle()(33, n=5); assert not s.orange
    s(33, lens=SUBJECT - 5 * DEPTH); assert not s.on and not s.orange       # one alone is no change
    s(33, lens=SUBJECT); assert s.on and not s.orange
    s(33, lens=SUBJECT - 5 * DEPTH, n=2); assert not s.on and s.orange      # on its way
    s(33, lens=SUBJECT - 2 * DEPTH); assert s.on and not s.orange           # good enough for the shutter
def test_a_search_of_ours_is_orange_while_it_runs():
    s = middle()(33, n=10); assert not s.orange
    s.ahead(5); assert s.orange
    s.tried(at(5, -1)); assert s.orange
    s.over(at(5, -1)); assert s.orange                                      # the lens is not there yet
    goal = s.r.output; s(33, lens=goal + 5 * DEPTH); assert not s.on and s.orange     # and still not
    s(33, lens=goal, n=3); assert s.on and not s.orange
def test_a_request_that_only_stays_is_no_search():
    """Phase detection is refused after a search: the plan of one unit, again and again."""
    s = middle()(33, n=10); s.ahead(5); s.tried(at(5, -1)); s.over(at(5, -1))
    s.request(HALF_PRESS); s.seen_as.clear()
    for _ in range(6):
        s.centre(); s.plan(); s.seen_as.append(s.orange); s.over(ran=True)
    assert not any(s.seen_as[4:])

def test_a_press_at_the_side_is_orange_until_its_first_result():
    """No goal, so Fuji's own scans, again and again: the shutter has "in focus" from the first on, and the square is green all the time."""
    s = middle(); s.arm.e.write(TOLD, 'B', 2); s.new_press(); assert s.orange                   # the word of the press before is still there
    assert s.begins(False) == 1 and s.begins(True) == 1 and s.ends(True, FIRST) == 0
    for scans in (True, True, False, False, True, True) * 3: assert s.begins(scans) == 0 and (not scans or s.ends(True) == 0)
def test_the_shutter_s_word_goes_bad_and_good_again():
    s = middle(); s.new_press(); s.begins(True); assert s.ends(True) == 0
    assert s.begins(True) == 0 and s.ends(False) == 1 and s.begins(True) == 1 and s.ends(True) == 0 and s.begins(True) == 0
def test_a_bad_word_without_a_record():
    """0x176dda4 tells the camera so, past our hooks: the next request sees it."""
    s = middle(); s.begins(False); s.arm.e.write(TOLD, 'B', 1); assert s.begins(True) == 1 and s.ends(True) == 0
def test_a_result_of_the_press_before_is_none_of_this_one():
    s = middle(); assert s.begins(True) == 0; s.new_press(); assert s.orange and s.ends(True) == 1
    s.begins(True); assert s.ends(True) == 0
def test_a_search_that_finds_nothing_stays_orange():
    s = middle(); s.begins(True); assert s.ends(False) == 1
    for _ in range(5): assert s.begins(False) == 1
@pytest.mark.parametrize('was', (0, 1))
def test_contrast_takes_over_in_column_3(was):
    """Too dark there for phase detection: from then on there are no records by it. Green stays green; orange becomes it with the first good result."""
    s = middle(); s(33, scene((3, 3)), (3, 3), lens=SUBJECT - 5 * DEPTH * was, n=2); assert s.orange == was
    s.arm.e.write(TOLD, 'B', 2)
    for scans in True, True, False, True: assert s.begins(scans) == was; was = 0; assert not scans or s.ends(True) == 0
def test_a_result_by_phase_after_a_plan_is_not_taken_for_one_by_contrast():
    s = middle(); s(33, scene((6, 3)), (6, 3), lens=SUBJECT - 5 * DEPTH, n=2); assert s.orange
    s.begins(False); s(33, scene((6, 3)), (6, 3), lens=SUBJECT - 5 * DEPTH); assert s.orange
def test_a_record_by_phase_ends_it():
    s = middle(); s.arm.e.write(TOLD, 'B', 1); assert s.begins(True) == 1; s(33, scene((6, 3)), (6, 3), lens=SUBJECT); assert not s.orange
def test_the_lens_is_not_moved_within_a_depth():
    """The original sends the lens only over more than one depth (0x17703a4, 0x10056 = 8 eighths): resting there it is green again."""
    s = middle(); s(33, scene((6, 3)), (6, 3), lens=SUBJECT - 5 * DEPTH, n=2); assert s.orange
    s(33, scene((6, 3)), (6, 3), lens=SUBJECT - DEPTH, n=2); assert not s.orange
