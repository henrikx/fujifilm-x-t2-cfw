"""UltraTrack in AF-S (ultratrack/follow/single.c, ultratrack/docs/ultratrack-af-s.md) in Unicorn, as it is in the build with the long file: each condition of its start, its end, and the move of the point, with the
firmware's functions as stand-ins that note who was called. The whole thing: the scenes af_s_* of ultratrack/emulator/guide.py."""
import os, struct
import pytest
unicorn = pytest.importorskip('unicorn')
from unicorn import arm_const as A
BUILT = os.environ.get('SINGLE_BUILT') or os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'all-locked-long')
if not os.path.exists(os.path.join(BUILT, 'follower.bin')):
    pytest.skip('LONG_FILE=1 all/build.sh locked first', allow_module_level=True)
with open(os.path.join(BUILT, 'follower.sym')) as f: SYM = {n: int(a, 16) for a, _, n in map(str.split, f)}
with open(os.path.join(BUILT, 'follower.bin'), 'rb') as f: CODE = f.read()
CALLED = {'start': 0x18879d0, 'stop': 0x1887a4c, 'runs': 0x1887b70, 'end': 0x17b059c, 'setting': 0xb510b8, 'all_points': 0xc1d6ac, 'event': 0xbf9df4, 'way': 0xc1d8b0, 'clock': 0xd19570,
          'kind': 0x1731c44, 'give': 0x1769a44, 'frame_message': 0x1875228, 'on': 0x15f28b4, 'send': 0x1731234, 'focus': 0x1634290}
FOCUS_MODE, POINT, HALF, AF_ON, AF_L, CHOSEN, DRIVE, MOVIE_VIEW, VALUE, FACES, ZOOM = 0x119f2bc, 0x119f2e8, 0x1193f76, 0x121ac55, 0x121ac56, 0x119357e, 0x119f25c, 0x1cfb269, 0x120d8a4, 0x1daea7c, 0x119f785
MESSAGE, RESULT, OUT, STACK, END = 0x1c6dc00, 0x1c00000, 0x2d00000, 0x2f00000, 0x2e00000
MARK, LEVER = 0x5afe, 0x33
ASKED, FOUND, REQUEST, OUTCOME = 0x1cf9cd0, 0x121a1d5, 0x1c10000, 0x10c7600

class Camera:
    def __init__(s, **changes):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0, 0x3000000)
        uc.mem_write(0x24200, CODE)
        s.answers, s.calls, s.now = {'runs': 0, 'kind': 0, 'setting': 0, 'all_points': 0}, [], 1000
        for name, at in CALLED.items():
            uc.mem_write(at, struct.pack('<I', 0xe12fff1e))
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, n, name: s.called(name), name, at, at)
        for at, v in ((FOCUS_MODE, 2), (HALF, 1), (AF_ON, 1), (AF_L, 1), (CHOSEN, 1), (DRIVE, 0x22), (POINT, 0)): s.put(at, v)
        for at, v in changes.values(): s.put(at, v)
    def put(s, at, v, fmt='b'): s.uc.mem_write(at, struct.pack('<' + fmt, v if fmt != 'b' or v < 128 else v - 256))
    def get(s, at, fmt='b'): return struct.unpack('<' + fmt, s.uc.mem_read(at, struct.calcsize('<' + fmt)))[0]
    def called(s, name):
        r = [s.uc.reg_read(A.UC_ARM_REG_R0 + i) for i in range(4)]
        if name == 'way':                                       # the firmware's: a step up from where the point is, or none
            for at, k in ((r[1], 0), (r[2], 1)): s.put(at, s.get(POINT + k) + 2 * (k and r[0] == 0x21))
        if name not in ('runs', 'clock', 'kind', 'setting', 'all_points', 'give', 'frame_message'): s.calls.append((name, *r[:2 if name == 'event' else 4 if name == 'start' else 1]))
        s.uc.reg_write(A.UC_ARM_REG_R0, s.now if name == 'clock' else s.answers.get(name, 0))
        for i in range(1, 4): s.uc.reg_write(A.UC_ARM_REG_R0 + i, 0xdeadbeef)
    def call(s, name, *args):
        for i, v in enumerate(args): s.uc.reg_write(A.UC_ARM_REG_R0 + i, v)
        s.uc.reg_write(A.UC_ARM_REG_SP, STACK); s.uc.reg_write(A.UC_ARM_REG_LR, END)
        s.uc.emu_start(SYM[name], END, count=20000)
        assert s.uc.reg_read(A.UC_ARM_REG_PC) == END and s.uc.reg_read(A.UC_ARM_REG_SP) == STACK
        return s.uc.reg_read(A.UC_ARM_REG_R0)
    def new(s):
        out, s.calls = s.calls, []
        return out
    def result(s, focused=True, kind=0, by='on_single_result'):
        s.uc.mem_write(RESULT, bytes((1, 1, 0, 0) if focused else (0, 0, 2, 2)) + bytes(0x1b0)); s.answers['kind'] = kind
        s.call(by, RESULT); return s.new()
    def ask(s, what, message=0x3d, mode=2):
        """The recording side takes a request for a focus mode and sends it: that mode, whether the firmware may tell that nothing is in focus, and the parts of the request."""
        s.uc.mem_write(ASKED, bytes((message, what)) + bytes(9) + bytes((mode,)))
        s.call('on_ask'); assert s.new() == [('on', message)] or s.uc.reg_read(A.UC_ARM_REG_PC) == END
        s.call('on_no_focus', 5, 5); told = s.new()
        s.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 15)); s.call('on_send', 6, REQUEST, 0x2c); assert s.new() == [('send', 6)]
        return s.get(ASKED + 11), told == [('focus', 5)], s.get(REQUEST + 8, 'I')
    def follow(s, at=(320, 240), face=0):
        """The frame task and the follower take the start, one frame."""
        s.uc.mem_write(MESSAGE, bytes(0x60)); s.put(MESSAGE + 0x3d, face); s.uc.mem_write(MESSAGE + 0x48, struct.pack('<2i', *at))
        s.call('single_press'); s.call('single_start', MESSAGE)
        s.call('single_started', s.get(MESSAGE + 0x41) == 2); s.answers['runs'] = 1; s.square(*s.message())
    def message(s): return struct.unpack('<2i', s.uc.mem_read(MESSAGE + 0x48, 8))
    def square(s, x, y, placed=1):
        s.uc.mem_write(SYM['square'], struct.pack('<7i', 16 * 34, int(256 * x), int(256 * y), 0, 0, 0, placed)); s.call('single_frame')
    def tick(s, ms=70, by='single_tick'):
        s.now += ms; shown = s.call(by, *(0x26,) * (by == 'single_screen')); return shown, s.new()
    def let_go(s):
        s.put(HALF, 0); s.put(AF_ON, 1); s.call('on_end'); s.answers['runs'] = 0; return s.new()
    def asked(s):
        """Let go, and the ui has drawn twice: our event is on its way. The first time only the end is seen."""
        s.let_go(); assert s.tick() == (1, []) and s.tick() == (1, [('event', LEVER, MARK)])
    def moved(s, key=0x21):
        """The menus' task takes our event."""
        s.put(VALUE, MARK, 'I')
        if s.call('on_lever', 0x31b, 0) != 2: return None
        s.call('on_place', key, OUT, OUT + 1, OUT + 2); s.new()
        for k in (0, 1): s.put(POINT + k, s.get(OUT + k))
        return s.get(OUT), s.get(OUT + 1)
START = ('start', 0, 0, 12, 6)

def locked(**kw):
    c = Camera(**kw); assert c.result() == [START]; c.follow(); return c

@pytest.mark.parametrize('kind', (0, 10))
@pytest.mark.parametrize('by', ('on_single_result', 'on_result'))
def test_it_starts_at_the_point_when_the_focus_is_found(kind, by):
    c = Camera(); c.put(POINT, -4); c.put(POINT + 1, 3)
    assert c.result(kind=kind, by=by) == [('start', 0, 0, 8, 3)]

@pytest.mark.parametrize('why', ({'focused': False}, {'kind': 9}, {'kind': 7}, {'kind': 3}))
def test_no_start_for_another_result(why): assert Camera().result(**why) == []
@pytest.mark.parametrize('at, v', ((FOCUS_MODE, 5), (FOCUS_MODE, 1), (FOCUS_MODE, 3), (FOCUS_MODE, 6), (FOCUS_MODE, 0), (CHOSEN, 0), (CHOSEN, 2), (CHOSEN, 0xff), (DRIVE, 0x2c), (MOVIE_VIEW, 1), (HALF, 0), (FACES, 1), (FACES, 5), (ZOOM, 3), (ZOOM, 1)))
def test_no_start_in_another_mode_or_when_not_chosen_or_let_go_already(at, v): assert Camera(x=(at, v)).result() == []

def test_an_ordinary_start_is_not_ours():
    c = Camera(); c.follow()
    assert c.get(MESSAGE + 0x41) == 0 and c.call('single') == 0 and c.tick() == (0, [])
    assert [x[0] for x in c.let_go()] == ['end'] and c.tick() == (0, []) and c.moved() is None

def test_with_a_face_the_firmware_s_own_follower():
    c = Camera(); c.result(); c.follow(face=1)
    assert c.get(MESSAGE + 0x41) == 0 and c.call('single') == 0
    c.let_go(); assert c.tick() == (0, []) and c.tick() == (0, [])

def test_the_point_goes_to_the_square_once():
    c = locked(); c.square(450, 155)
    assert c.tick() == (1, [])
    assert [x[0] for x in c.let_go()] == ['end']
    assert c.tick() == (1, []) and c.tick() == (1, [('event', LEVER, MARK)])
    assert c.moved() == (6, 4) and c.moved() is None                    # a second event of ours does nothing
    assert c.tick() == (0, []) and c.tick(200) == (0, [])

@pytest.mark.parametrize('all_points, at, want', ((0, (453, 150), (6, 4)), (1, (433, 170), (5, 3)), (1, (212, 301), (-5, -3)), (0, (639, 20), (12, 6)), (1, (0, 479), (-12, -6)), (1, (-200, 900), (-12, -6)),
                                                 (0, (320, 262.6), (0, -2)), (1, (331.4, 240), (1, 0))))
def test_the_nearest_point(all_points, at, want):
    c = locked(); c.answers['all_points'] = all_points; c.square(*at); c.asked()
    assert c.moved() == want

def test_a_start_beside_the_middle():
    c = Camera(); c.put(POINT, -6); c.put(POINT + 1, 4); c.result(); c.follow((186, 150)); c.square(320, 240); c.asked()
    assert c.moved() == (0, 0)

def test_not_recomposed_the_point_stays():
    c = locked(); c.square(330, 230); c.let_go()
    assert c.tick() == (0, []) and c.tick(200) == (0, [])
def test_never_placed_the_point_stays():
    c = Camera(); c.result(); c.call('single_press'); c.call('single_start', MESSAGE); c.call('single_started', 1); c.let_go()
    assert c.tick() == (0, []) and c.tick(200) == (0, [])

def test_it_is_tried_ten_times_and_no_more():
    c = locked(); c.square(450, 155); c.let_go()
    assert sum(len(c.tick(50)[1]) for _ in range(90)) == 10
    assert c.moved() is None

def test_not_after_a_long_time_elsewhere():
    c = locked(); c.square(450, 155); c.let_go(); assert c.tick(6000) == (0, [])
    c = locked(); c.square(450, 155); c.asked(); assert c.tick(6000) == (0, []) and c.moved() is None
def test_the_clock_starts_again_at_0():
    c = Camera(); c.now = 0xffffff00; c.result(); c.follow(); c.square(450, 155); c.now += 200; c.asked()
    assert c.moved() == (6, 4)

@pytest.mark.parametrize('at, v', ((POINT, 2), (POINT + 1, -2), (FOCUS_MODE, 5), (FOCUS_MODE, 3)))
def test_moved_by_hand_or_the_switch_turned(at, v):
    c = locked(); c.square(450, 155); c.let_go(); c.put(at, v)
    assert c.tick() == (0, []) and c.moved() is None

def test_a_press_before_the_move():
    c = locked(); c.square(450, 155); c.let_go(); c.tick(1)
    c.put(HALF, 1); assert c.tick(200)[1] == []                         # not while something is held
    c.result(); assert c.moved() is None

def test_af_l_takes_over():
    c = locked(); c.put(AF_L, 2); c.square(400, 200)
    assert c.let_go() == [] and c.uc.reg_read(A.UC_ARM_REG_R0) == 0x11; c.answers['runs'] = 1
    c.square(450, 155); assert c.tick() == (1, [])
    c.put(AF_L, 1); assert c.tick() == (1, [('stop', 0)]); c.answers['runs'] = 0
    assert c.tick() == (1, []) and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
def test_the_switch_turned_while_af_l_holds():
    c = locked(); c.put(AF_L, 2); c.let_go(); c.answers['runs'] = 1; c.put(FOCUS_MODE, 5)
    assert c.tick()[1] == [('stop', 0)]
@pytest.mark.parametrize('elsewhere', (0xc9, 0xf7, 0x69, 0))
def test_af_l_let_go_in_playback_or_a_menu_ends_it_there(elsewhere):
    def screen(ms): c.now += ms; c.call('single_screen', elsewhere); return c.new()
    for away, moves in (500, 1), (20000, 0):
        c = locked(); c.put(AF_L, 2); c.let_go(); c.answers['runs'] = 1; c.square(450, 155); c.tick()
        assert screen(100) == [] and screen(3000) == []                 # AF-L still holds
        c.put(AF_L, 1); assert screen(70) == [('stop', 0)]; c.answers['runs'] = 0
        assert screen(away) == []
        assert sum(len(c.tick()[1]) for _ in range(3)) >= moves and (c.moved() == (6, 4)) == moves
def test_af_l_let_go_where_nothing_was_drawn():
    """When it was is not known: it counts from when AF-L was last seen to hold, so the point is never moved too late."""
    c = locked(); c.put(AF_L, 2); c.let_go(); c.answers['runs'] = 1; c.square(450, 155); c.tick(); c.put(AF_L, 1)
    assert c.tick(9000)[1] == [('stop', 0)]; c.answers['runs'] = 0
    assert c.tick() == (0, []) and c.tick(200) == (0, []) and c.moved() is None

def test_let_go_before_the_frame_task_has_the_start():
    c = Camera(); c.result(); c.let_go(); c.follow(); c.square(450, 155)
    calls = [c.tick(50)[1] for _ in range(12)]
    assert calls[:3] == [[]] * 3 and [('stop', 0)] in calls and 2 <= sum(map(len, calls)) <= 3         # again if it still runs, not at every drawing
    c.answers['runs'] = 0; assert c.tick() == (1, []) and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
def test_the_same_with_af_l_taking_over():
    c = Camera(); c.result(); c.put(AF_L, 2); assert c.let_go() == []; c.follow(); c.square(450, 155)
    assert all(c.tick() == (1, []) for _ in range(20))
    c.put(AF_L, 1); assert c.tick() == (1, [('stop', 0)])
def test_the_firmware_s_own_end_is_waited_for():
    c = locked(); c.square(450, 155); c.let_go(); c.answers['runs'] = 1
    assert c.tick() == (1, []) and c.tick() == (1, []) and c.tick() == (1, [('stop', 0)])

@pytest.mark.parametrize('held', (0, 1))
def test_magnified_during_the_lock_it_stops_and_nothing_is_moved(held):
    c = locked(); c.square(450, 155); c.put(AF_L, 1 + held); c.tick(); c.put(ZOOM, 3)
    assert c.tick() == (1, [('stop', 0)]); c.square(460, 155); c.answers['runs'] = 0
    assert c.tick() == (0, [])
    c.put(ZOOM, 0); assert c.tick() == (0, []); c.let_go()
    assert all(c.tick() == (0, []) for _ in range(5)) and c.moved() is None
def test_magnified_before_the_move():
    c = locked(); c.square(450, 155); c.asked(); c.put(ZOOM, 3); assert c.moved() is None
    assert c.tick() == (0, []); c.put(ZOOM, 0); assert c.tick() == (0, []) and c.moved() is None
    c = locked(); c.square(450, 155); c.asked(); c.put(ZOOM, 3); c.call('single_screen', 0x69); c.put(ZOOM, 0)    # a view of its own, not one of those for shooting
    assert c.new() == [] and c.tick(200) == (0, [])
def test_magnified_before_the_frame_task_has_the_start():
    c = Camera(); c.result(); c.put(ZOOM, 3); c.tick(); c.follow(); assert ('stop', 0) in c.tick()[1]
def test_after_the_magnified_view_the_next_lock_is_as_ever():
    c = locked(); c.put(ZOOM, 3); c.tick(); c.answers['runs'] = 0; c.tick(); c.put(ZOOM, 0); c.let_go()
    c.put(HALF, 1); assert c.result() == [START]; c.follow(); c.square(450, 155); c.asked(); assert c.moved() == (6, 4)
def test_af_l_with_continuous_af_ends_as_before():
    c = Camera(x=(FOCUS_MODE, 5)); c.put(AF_L, 2)
    assert [x[0] for x in c.let_go()] == ['end']

def test_a_burst_that_ends_the_follower():
    """It goes on where it was, now and then only, and the point is still that of the first start."""
    c = locked(); c.square(400, 200); c.answers['runs'] = 0
    assert c.tick() == (1, [START]); c.follow(); assert c.message() == (400, 200)
    c.answers['runs'] = 0; assert c.tick(50) == (1, []) and c.tick(300) == (1, [START])
    c.follow(); c.square(450, 155); c.asked(); assert c.moved() == (6, 4)

def test_focused_anew_while_it_follows():
    c = locked(); c.square(450, 155)
    assert c.result(kind=0) == [('stop', 0), START]; c.follow(); c.let_go(); assert c.tick() == (0, [])

def test_the_lever_itself_is_as_before():
    c = locked(); c.square(450, 155); c.asked(); c.put(VALUE, 0, 'I')
    for setting in 0, 1, 2: c.answers['setting'] = setting; assert c.call('on_lever', 0x31b, 0) == setting
    c.call('on_place', 0x21, OUT, OUT + 1, OUT + 2); assert (c.get(OUT), c.get(OUT + 1)) == (0, 2)
    assert c.moved() is not None

def test_only_in_the_views_for_shooting():
    for number, yes in ((0x26, 1), (0x2a, 1), (0x42, 1), (0x87, 1), (0x8f, 1), (1, 1), (0, 0), (0xf7, 0), (0xc9, 0), (0x43, 0), (0x46, 0), (0x67, 0), (0x78, 0), (0x90, 0), (0xffffffff, 0)):
        c = locked(); c.square(450, 155); c.let_go(); c.tick(); c.now += 70; c.call('single_screen', number)
        assert len(c.new()) == yes, hex(number)

def test_the_screen_s_own_function_is_called_as_before():
    for answer in 0, 1, 2:
        c = Camera(); uc = c.uc; there = 0x2716e68; uc.mem_write(there, struct.pack('<2I', 0xe3a00000 | answer, 0xe12fff1e))
        for r, v in ((A.UC_ARM_REG_R0, there), (A.UC_ARM_REG_R4, 0x26), (A.UC_ARM_REG_SP, STACK), (A.UC_ARM_REG_R5, 55)): uc.reg_write(r, v)
        uc.emu_start(SYM['hook_screen'], 0x24c0380, count=2000)
        assert (uc.reg_read(A.UC_ARM_REG_PC), uc.reg_read(A.UC_ARM_REG_R0), uc.reg_read(A.UC_ARM_REG_SP), uc.reg_read(A.UC_ARM_REG_R4)) == (0x24c0380, answer, STACK, 0x26)
        assert (uc.reg_read(A.UC_ARM_REG_CPSR) >> 30 & 1) == (answer == 1)

HALF_PRESS, PICTURE, BUTTON = 0, 1, 16                                  # what the menus ask for
AS_EVER, NOT_FOCUSED = (2, True, 15), (0, False, 15)                    # on_send() touches AF-ON's only: for the others the firmware goes by the focus mode
def by_button(**kw):
    """AF-ON holds the focus."""
    c = Camera(**kw); c.put(HALF, 0); c.put(AF_ON, 2); c.put(FOUND, 2); c.put(OUTCOME, 2); assert c.result(kind=10) == [START]; c.follow(); return c

def test_a_half_press_while_af_on_holds_does_not_focus_and_nor_do_its_pictures():
    c = by_button(); c.square(450, 155)
    for _ in range(3): assert c.ask(HALF_PRESS) == NOT_FOCUSED and c.ask(PICTURE) == NOT_FOCUSED
    c.put(HALF, 1); c.put(AF_ON, 1); c.put(FOUND, 0); assert c.ask(PICTURE) == NOT_FOCUSED         # AF-ON let go, the half press holds on
    c.asked(); assert c.moved() == (6, 4)
    c.put(HALF, 1); assert c.ask(HALF_PRESS) == AS_EVER and c.ask(PICTURE) == AS_EVER              # and the next one is an ordinary one
def test_also_before_the_follower_has_its_first_picture():
    c = Camera(); c.put(AF_ON, 2); c.put(FOUND, 2); c.put(OUTCOME, 2); c.result(kind=10); assert c.ask(HALF_PRESS) == NOT_FOCUSED
    c.call('single_press'); assert c.ask(HALF_PRESS) == NOT_FOCUSED
def test_af_on_asked_for_again_after_a_picture():
    c = by_button(); assert c.ask(BUTTON) == (0, False, 3)
    c.put(FOUND, 1); assert c.ask(BUTTON) == AS_EVER                                               # pressed anew
    c = by_button(); c.put(AF_ON, 1); assert c.ask(BUTTON) == AS_EVER

@pytest.mark.parametrize('at, v', ((AF_ON, 1), (FOUND, 0), (FOUND, 1), (OUTCOME, 1), (OUTCOME, 0), (CHOSEN, 0), (ZOOM, 3), (DRIVE, 0x2c), (MOVIE_VIEW, 1), (FOCUS_MODE, 1), (FOCUS_MODE, 5), (FOCUS_MODE, 3)))
def test_a_half_press_focuses_in_every_other_case(at, v):
    c = by_button(); c.put(at, v)
    for what in HALF_PRESS, PICTURE, BUTTON: assert c.ask(what) == AS_EVER
def test_a_half_press_focuses_when_nothing_of_ours_follows():
    c = Camera(); c.put(AF_ON, 2); c.put(FOUND, 2); c.put(OUTCOME, 2); assert c.ask(HALF_PRESS) == AS_EVER
    c = Camera(x=(FACES, 1)); c.put(AF_ON, 2); c.put(FOUND, 2); c.put(OUTCOME, 2); c.result(kind=10); assert c.ask(HALF_PRESS) == AS_EVER
    c = by_button(); c.let_go(); c.put(AF_ON, 2); assert c.ask(HALF_PRESS) == AS_EVER             # a new one that found nothing, before the last one's end is seen
def test_the_switch_turned_in_a_half_press_that_only_metered():
    c = by_button(); c.ask(HALF_PRESS); c.put(FOCUS_MODE, 5); assert c.ask(PICTURE, mode=5) == (5, True, 15)
def test_other_messages_and_requests_are_left_alone():
    c = by_button(); c.ask(HALF_PRESS)
    assert c.ask(HALF_PRESS, message=0x11)[0] == 2
    for what in 3, 5, 6, 8, 9, 10, 12, 13, 15: assert c.ask(what)[0] == 2
