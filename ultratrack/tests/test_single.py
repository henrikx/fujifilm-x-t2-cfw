"""UltraTrack in AF-S (ultratrack/follow/single.c, ultratrack/docs/ultratrack-af-s.md) in Unicorn, as it is in the build with the long file: each condition of its start, its end, and the move of the point, with the
firmware's functions as stand-ins that note who was called. The whole thing: the scenes af_s_* of ultratrack/emulator/guide.py."""
import os, random, struct
import pytest
unicorn = pytest.importorskip('unicorn')
from unicorn import arm_const as A
BUILT = os.environ.get('SINGLE_BUILT') or os.path.join(os.path.dirname(__file__), '..', '..', 'work', 'all-locked-long')
if not os.path.exists(os.path.join(BUILT, 'follower.bin')):
    pytest.skip('LONG_FILE=1 all/build.sh locked first', allow_module_level=True)
with open(os.path.join(BUILT, 'follower.sym')) as f: SYM = {n: int(a, 16) for a, _, n in map(str.split, f)}
with open(os.path.join(BUILT, 'follower.bin'), 'rb') as f: CODE = f.read()
CALLED = {'start': 0x18879d0, 'stop': 0x1887a4c, 'runs': 0x1887b70, 'end': 0x17b059c, 'setting': 0xb510b8, 'all_points': 0xc1d6ac, 'event': 0xbf9df4, 'way': 0xc1d8b0, 'clock': 0xd19570,
          'kind': 0x1731c44, 'give': 0x1769a44, 'frame_message': 0x1875228, 'on': 0x15f28b4, 'send': 0x1731234, 'focus': 0x1634290, 'half': 0x15c69d4, 'button': 0x15c723c, 'picture': 0xc198b0, 'places': 0xcfb518, 'points': 0xc19924, 'within': 0xc199ac}
FOCUS_MODE, POINT, HALF, AF_ON, AF_L, CHOSEN, DRIVE, MOVIE_VIEW, VALUE, FACES, ZOOM = 0x119f2bc, 0x119f2e8, 0x1193f76, 0x121ac55, 0x121ac56, 0x119357e, 0x119f25c, 0x1cfb269, 0x120d8a4, 0x1daea7c, 0x119f785
MESSAGE, RESULT, OUT, STACK, END = 0x1c6dc00, 0x1c00000, 0x2d00000, 0x2f00000, 0x2e00000
MARK, LEVER = 0x5afe, 0x33
ASKED, FOUND, REQUEST, OUTCOME = 0x1cf9cd0, 0x121a1d5, 0x1c10000, 0x10c7600
RECORDED, NEWEST, FOCUSED_AT, SENT, FRAME = 0x10cd5e4, 0x10c2fe0, 0x118bbe8, 0x1cd92f4, 0x119f2ea
QUIET = 'runs', 'clock', 'kind', 'setting', 'all_points', 'give', 'frame_message', 'picture', 'places', 'points', 'within'

class Camera:
    def __init__(s, **changes):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0, 0x3000000)
        uc.mem_write(0x24200, CODE)
        s.answers, s.calls, s.now, s.shape = {'runs': 0, 'kind': 0, 'setting': 0, 'all_points': 0}, [], 1000, (24, 12)
        for name, at in CALLED.items():
            uc.mem_write(at, struct.pack('<I', 0xe12fff1e))
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, n, name: s.called(name), name, at, at)
        for at, v in ((FOCUS_MODE, 2), (HALF, 1), (AF_ON, 1), (AF_L, 1), (CHOSEN, 1), (DRIVE, 0x22), (POINT, 0)): s.put(at, v)
        for at, v in changes.values(): s.put(at, v)
        uc.mem_write(FRAME, b'\1\1')
        for at in SENT, RECORDED, RECORDED + 0x1fa0: uc.mem_write(at, struct.pack('<2i', *s.of_menus()))
    def put(s, at, v, fmt='b'): s.uc.mem_write(at, struct.pack('<' + fmt, v if fmt != 'b' or v < 128 else v - 256))
    def get(s, at, fmt='b'): return struct.unpack('<' + fmt, s.uc.mem_read(at, struct.calcsize('<' + fmt)))[0]
    def called(s, name):
        r = [s.uc.reg_read(A.UC_ARM_REG_R0 + i) for i in range(4)]
        if name == 'way':                                       # the firmware's: a step up from where the point is, or none
            for at, k in ((r[1], 0), (r[2], 1)): s.put(at, s.get(POINT + k) + 2 * (k and r[0] == 0x21))
        if name == 'points': s.put(r[1], s.shape[0], 'I'); s.put(r[2], s.shape[1], 'I')
        if name == 'within':                                    # the firmware's: test_the_firmware_s_own_limits
            more = struct.unpack('<4I2iI', s.uc.mem_read(s.uc.reg_read(A.UC_ARM_REG_SP), 28)); assert more[2:4] == (0, 0)
            for at, v, m in zip(more[4:6], r[:2], (r[2] // 2 - more[0] // 2, r[3] // 2 - more[1] // 2)): s.put(at, max(-m, min(m, v - (v >> 31 << 32))))
        if name not in QUIET: s.calls.append((name, *r[:2 if name == 'event' else 4 if name == 'start' else 1]))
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
    def recorded(s, which=None):
        """The point that the recording side has, in the copy in use or that one."""
        x, y = struct.unpack('<2i', s.uc.mem_read(RECORDED + 0x1fa0 * (s.get(NEWEST, 'I') if which is None else which), 8)); return x - 12, 6 - y
    def of_menus(s):
        """The point as the menus send it in this focus mode (0xd09450): the zones count in other steps, ALL and tracking in AF-S send none, so the last one stays."""
        mode = s.get(FOCUS_MODE)
        if mode not in (0, 2, 3, 5, 6, 7): return struct.unpack('<2i', s.uc.mem_read(SENT, 8))
        x, y = (6, 3) if mode & 1 else (12, 6); return x + s.get(POINT), y - s.get(POINT + 1)
    def settings(s):
        """The menus send all settings. The recording side compares them with the last ones, copies the record in use to the other one, writes to that what differs, and takes it into use (0xd09450, 0xd35bb0)."""
        newest = s.get(NEWEST, 'I'); old, new = RECORDED + 0x1fa0 * newest, RECORDED + 0x1fa0 * (1 - newest)
        s.uc.mem_write(new, bytes(s.uc.mem_read(old, 8)))
        if s.of_menus() != struct.unpack('<2i', s.uc.mem_read(SENT, 8)):
            for at in SENT, new: s.uc.mem_write(at, struct.pack('<2i', *s.of_menus()))
        s.put(NEWEST, 1 - newest, 'I')
    def focused(s): return struct.unpack('<2i', s.uc.mem_read(FOCUSED_AT, 8))
    def sent(s): return struct.unpack('<2i', s.uc.mem_read(SENT, 8))
    def even(s): return s.uc.mem_read(RECORDED + 0x1fa0 * s.get(NEWEST, 'I'), 8) == s.uc.mem_read(SENT, 8)
    def press(s, by='on_half', focused=True, resent=False):
        """A press as the menus and the recording side take it, then the measurement: where it focused, and what was called for the result."""
        s.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); s.call(by, REQUEST); assert [x for x in s.new() if x[0] != 'way'] == [('half' if by == 'on_half' else 'button', REQUEST)]
        s.put(*((HALF, 1) if by == 'on_half' else (AF_ON, 2)))
        s.ask(0 if by == 'on_half' else 16)
        if resent: s.settings()
        at = s.recorded(); s.uc.mem_write(FOCUSED_AT, struct.pack('<2i', 12 + at[0], 6 - at[1]))
        return at, s.result(focused, 0 if by == 'on_half' else 10)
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
        s.settings()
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
    c = Camera(); c.now = 0xffffff00; c.result(); c.follow(); c.square(450, 155); c.now += 300; c.asked()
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

def quick(**kw):
    """Focused, recomposed, let go; the point is still the old one."""
    c = locked(**kw); c.settings(); c.settings(); c.square(450, 155); c.let_go(); return c
def pixels(point): return round(320 + 22.4 * point[0]), round(240 - 22.4 * point[1])
def started(at): return ('start', 0, 0, 12 + at[0], 6 - at[1])

@pytest.mark.parametrize('ticks', (0, 1, 2, 3))
@pytest.mark.parametrize('by', ('on_half', 'on_button'))
def test_a_press_before_the_move_focuses_at_the_subject_and_follows_from_there(ticks, by):
    """Before the ui has seen the end, while the move waits, and while our event is on its way: that one does nothing any more."""
    c = quick()
    for _ in range(ticks): c.tick()
    other = c.recorded(1 - c.get(NEWEST, 'I'))
    assert c.press(by) == ((6, 4), [started((6, 4))]) and (c.get(POINT), c.get(POINT + 1)) == (0, 0) and c.recorded(1 - c.get(NEWEST, 'I')) == other
    assert c.moved() is None and c.tick()[1] == []
    c.follow(pixels((6, 4))); c.square(200, 330); assert c.tick(200) == (1, [])
    c.asked(); assert c.moved() == (-6, -4)
def test_the_ui_may_draw_anywhere_while_the_result_is_taken():
    """It has nothing to put right then: the place asked for is ours until the follower starts there, after any instruction of single_result()."""
    def quick_result(): c = quick(); c.press(focused=False); c.uc.mem_write(RESULT, bytes((1, 1, 0, 0)) + bytes(0x1b0)); c.new(); return c
    after, ends = 0, False
    while not ends:
        c = quick_result(); after += 1
        for reg, v in ((A.UC_ARM_REG_R0, RESULT), (A.UC_ARM_REG_SP, STACK), (A.UC_ARM_REG_LR, END)): c.uc.reg_write(reg, v)
        c.uc.emu_start(SYM['single_result'], END, count=after); at = c.uc.reg_read(A.UC_ARM_REG_PC); ends = at == END
        if not ends:
            was = c.uc.context_save(); c.uc.reg_write(A.UC_ARM_REG_SP, STACK - 0x10000); c.uc.reg_write(A.UC_ARM_REG_LR, END); c.uc.emu_start(SYM['single_tick'], END, count=20000)
            assert c.uc.reg_read(A.UC_ARM_REG_PC) == END; c.uc.context_restore(was); c.uc.emu_start(at | (c.uc.reg_read(A.UC_ARM_REG_CPSR) >> 5 & 1), END, count=20000)
        assert c.uc.reg_read(A.UC_ARM_REG_PC) == END and c.new() == [started((6, 4))] and c.recorded() == (6, 4), (after, hex(at))
    assert after > 50
def test_the_live_view_measures_there_as_soon_as_he_lets_go():
    """Else the press finds no measurement for the place, and Fujifilm's firmware makes one first: 130 ms in the emulator."""
    c = quick(); assert c.recorded() == (6, 4) and c.recorded(1 - c.get(NEWEST, 'I')) == (0, 0) and (c.get(POINT), c.get(POINT + 1)) == (0, 0)
    c = locked(); c.settings(); c.square(330, 230); c.let_go(); assert c.recorded() == (0, 0)       # not recomposed
    c = locked(); c.settings(); c.square(450, 155); c.put(AF_ON, 2); c.call('on_end'); assert c.recorded() == (0, 0)
    c = locked(); c.settings(); c.square(450, 155); c.put(CHOSEN, 0); c.let_go(); assert c.recorded() == (0, 0)
    for grid, want in (1, (5, 3)), (0, (6, 4)):
        c = Camera(); c.settings(); c.answers['all_points'] = grid; c.press(); c.follow(); c.square(433, 170); c.let_go(); assert c.recorded() == want
def test_then_one_move_also_if_he_has_not_turned():
    c = quick(); c.press(); c.follow(pixels((6, 4))); c.asked(); assert c.moved() == (6, 4) and c.moved() is None
    assert all(c.tick(200) == (0, []) for _ in range(5))
def test_three_in_a_row():
    c = quick(); c.press(); c.follow(pixels((6, 4))); c.square(200, 330); c.let_go()
    want = c.press()[0]; assert want == (-6, -4); c.follow(pixels(want)); c.square(320, 240); c.let_go(); assert c.press() == ((0, 0), [START])
    c.follow(); c.let_go(); assert c.tick() == (0, []) and c.tick(200) == (0, [])                 # back where the menus have it: no move
def test_let_go_again_before_anything_followed():
    c = quick(); c.press(); c.let_go(); assert c.press() == ((6, 4), [started((6, 4))])
    c.call('single_press'); c.call('single_start', MESSAGE); c.call('single_started', 0); c.let_go()                             # the follower did not begin
    assert c.tick()[1] == [] and c.tick(200)[1] == [] and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
    c = quick(); c.press(); c.call('single_press'); c.let_go()                                     # it was ended before it had its start
    assert c.tick() == (1, []) and c.tick(200)[1] == [] and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4) and c.tick() == (0, [])
def test_the_subject_not_found_at_the_second_press():
    c = quick(); c.tick(); assert c.press(focused=False) == ((6, 4), [])
    for _ in range(100): assert c.tick() == (1, [])                                                # held for 7 s: the square stays
    c.let_go(); assert c.tick(120)[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
def test_our_event_that_comes_with_the_press_waits():
    """The menus note the button as held some ms after they have asked for the focus."""
    c = quick(); c.tick(); c.tick(); c.uc.mem_write(REQUEST, bytes(12)); c.call('on_half', REQUEST); c.new(); assert c.moved() is None and c.tick(50) == (1, [])
def test_settings_sent_in_between_are_seen():
    """Without a new point in them ours stays, in the other copy. With one it has focused there, so that is where the square starts."""
    c = quick(); assert c.press(resent=True) == ((6, 4), [started((6, 4))])
    c = quick(); c.put(POINT, 2); c.settings(); assert c.recorded() == (2, 0) and c.press() == ((2, 0), [started((2, 0))]); c.follow(pixels((2, 0))); c.let_go(); assert c.tick() == (0, []) and c.tick(200) == (0, []) and c.even()
def test_the_limits_for_a_large_frame():
    c = quick(); c.square(639, 20); assert c.press()[0] == (12, 6)
@pytest.mark.parametrize('at, v', ((POINT, 2), (POINT + 1, -2)))
def test_his_own_move_counts(at, v):
    c = quick(); c.tick(); c.put(at, v); c.settings(); his = c.get(POINT), c.get(POINT + 1); assert c.press() == (his, [started(his)])
    c = quick(); c.tick(); c.tick(); c.put(at, v); assert c.moved() is None                       # his came first
@pytest.mark.parametrize('at, v', ((FOCUS_MODE, 5), (FOCUS_MODE, 1), (FOCUS_MODE, 3), (CHOSEN, 0), (ZOOM, 3), (DRIVE, 0x2c), (MOVIE_VIEW, 1)))
def test_nothing_in_every_other_case(at, v):
    c = quick(); c.tick(); c.put(at, v)
    if at == FOCUS_MODE: c.settings()                                                             # the menus send them with the new mode
    c.press(); assert c.even() and c.focused() == c.sent() and c.tick()[1] == [] and c.even()
    c = quick(); c.tick(); c.put(at, v); c.settings(); c.tick(); assert c.even()                  # without a press
def test_not_long_after():
    c = quick(); c.now += 6000; assert c.press()[0] == (0, 0)
    c = quick(); c.tick(); c.now += 6000; assert c.press()[0] == (0, 0)
def test_a_move_that_never_came_leaves_nothing():
    """The recording side has the new place, but the menus never took our event: it gets the old one again, and the next press is where the frame is."""
    c = quick(); c.press(); c.let_go(); c.follow(); c.tick(); c.answers['runs'] = 0; c.tick(); assert c.recorded() == (6, 4); c.tick(6000); assert c.recorded() == (0, 0)
    assert c.tick() == (0, []) and c.press() == ((0, 0), [START])
def test_a_face_at_the_second_press():
    c = quick(); c.put(FACES, 1); assert c.press()[1] == [] and c.tick() == (0, []); c.put(FACES, 0); c.let_go(); assert c.tick(200) == (0, []) and c.press() == ((0, 0), [START])
def test_one_lock_with_two_buttons_asks_at_the_point():
    """AF-ON during the half press, and the half press in the first moment of AF-ON, as ever; and a half press under AF-L."""
    c = locked(); c.settings(); c.square(450, 155); assert c.press('on_button')[0] == (0, 0)
    c = locked(); c.settings(); c.square(450, 155); c.put(HALF, 0); c.put(AF_ON, 2); assert c.press()[0] == (0, 0)
    c = locked(); c.settings(); c.square(450, 155); c.put(HALF, 0); c.put(AF_L, 2); assert c.press()[0] == (0, 0)
def test_af_on_let_go_puts_nothing():
    c = quick(); c.uc.mem_write(REQUEST, struct.pack('<2I', 0, 1)); c.call('on_button', REQUEST); assert c.new() == [('button', REQUEST)]
def test_magnified_after_a_quick_press():
    c = quick(); c.press(); c.follow(pixels((6, 4))); c.square(400, 200); c.put(ZOOM, 3); c.tick(); c.answers['runs'] = 0; c.tick(); c.put(ZOOM, 0); c.let_go()
    assert all(c.tick()[1] == [] for _ in range(5)) and c.tick()[0] == 0 and c.press() == ((0, 0), [START])

@pytest.mark.parametrize('mode', (0, 1, 3, 4, 5, 6))
@pytest.mark.parametrize('screen', (0x26, 0xc9, None))
def test_the_focus_switch_before_the_move_leaves_nothing_at_the_recording_side(mode, screen):
    """2026-12-28: turned 40 ms after letting go, the new mode's settings had no new point, so ours stayed: AF-C focused there, and so did AF-S for ever after. Also if nothing is drawn before the press."""
    c = quick(); c.now += 40; c.put(FOCUS_MODE, mode); c.settings(); assert c.even() == (mode in (3, 5))
    if screen: c.now += 70; c.call('single_screen', screen); assert c.even()
    c.press(); assert c.even() and c.focused() == c.sent()
    for m in 5, 2: c.let_go(); c.tick(); c.put(FOCUS_MODE, m); c.settings(); c.tick()
    assert c.even() and c.press() == ((0, 0), [START])
def test_at_the_limit_of_a_large_frame():
    """2026-12-28: the frame was as far out as it can go, he recomposed further and let go: the move ends where it began, so the menus send no point, and (12, 6) stayed at the recording side."""
    c = Camera(); c.uc.mem_write(FRAME, b'\5\5'); c.put(POINT, 10); c.put(POINT + 1, 4); c.settings(); c.press(); c.follow(pixels((10, 4))); c.square(620, 60); c.let_go(); assert c.recorded() == (10, 4)
    c.tick(); c.tick(); assert c.moved() == (10, 4); c.tick(); assert c.even() and c.press()[0] == (10, 4)
def test_the_picture_s_shape_and_the_frame_s_size_count_from_letting_go():
    c = locked(); c.shape = 16, 12; c.press(); c.follow(); c.square(639, 20); c.let_go(); assert c.recorded() == (8, 6)
    c.uc.mem_write(FRAME, b'\3\3'); assert c.press()[0] == (7, 5)
def test_a_quick_press_back_to_the_old_point_ended_by_af_l():
    """What ends it records nothing, and the move is none: the place of the quick press stayed."""
    c = quick(); c.press(); c.follow(pixels((6, 4))); c.square(320, 240); c.put(AF_L, 2); c.let_go(); c.answers['runs'] = 1; c.put(HALF, 0); c.tick(); c.put(AF_L, 1); c.tick(); c.answers['runs'] = 0
    c.tick(); c.tick(); c.tick(); c.moved(); c.tick(); assert c.even() and c.recorded() == (0, 0) and c.press() == ((0, 0), [START])
def test_a_press_long_after_af_l_with_nothing_drawn_focuses_at_the_point():
    """AF-L took over after a quick press and is let go; nothing is drawn for longer than LATE. The new press is held already when the request is looked at: it must not make AF-L's lock seem to go on."""
    for after, there in (100, False), (6000, True):
        c = quick(); c.press(); c.follow(pixels((6, 4))); c.square(400, 200); c.put(AF_L, 2); c.let_go(); c.put(HALF, 0); c.tick(); c.put(AF_L, 1); c.answers['runs'] = 0; c.now += after
        assert (c.press()[0] == (0, 0)) == there, after

def test_new_settings_begun_while_ours_is_taken_away():
    """They are a copy from before it: seen at the next drawing."""
    c = quick(); c.put(FOCUS_MODE, 5); c.now += 70; c.call('single_tick'); assert c.even()
    c.uc.mem_write(RECORDED + 0x1fa0 * (1 - c.get(NEWEST, 'I')), struct.pack('<2i', 18, 2)); c.put(NEWEST, 1 - c.get(NEWEST, 'I'), 'I'); assert not c.even()
    c.tick(); assert c.even()

class Life(Camera):
    """He does anything, in any order, and the menus, the ui, the follower and the recording side take it in their own time. What each step was is in told."""
    def __init__(s, seed):
        super().__init__(); s.random, s.told, s.event, s.L = random.Random(seed), [], 0, 0; s.put(HALF, 0); s.screen, s.unsent, s.begun = 0x26, False, False
    def do(s, what, *more): s.told.append((what, *more)); return getattr(s, 'he_' + what)(*more)
    def draw(s, ms):
        s.now += ms; s.call('single_screen', s.screen)
        for call in s.new():
            if call[0] == 'event': s.event += 1
            elif call[0] == 'stop': s.answers['runs'] = 0
            elif call[0] == 'start': s.begun = call[3] - 12, 6 - call[4]
    def menus(s):
        """The menus' task takes what is waiting for it."""
        if s.event and s.screen == 0x26: s.event -= 1; s.moved()
        if s.unsent: s.settings(); s.unsent = False
    def frames(s):
        """The frame task and the follower: the start is ours or none."""
        if s.begun: at, s.begun = s.begun, False; s.follow(pixels(at)); s.stood = at
    def he_press(s, by, focused, slow):
        if s.get(HALF) == 1 or s.get(AF_ON) == 2 or s.screen != 0x26: return
        s.menus(); s.frames(); s.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); s.call(by, REQUEST)
        if slow: s.now += 5; s.call('single_tick')              # the ui in between
        s.new(); s.ask(0 if by == 'on_half' else 16, mode=s.get(FOCUS_MODE)); s.put(*((HALF, 1) if by == 'on_half' else (AF_ON, 2)))
        at = struct.unpack('<2i', s.uc.mem_read(RECORDED + 0x1fa0 * s.get(NEWEST, 'I'), 8)); s.uc.mem_write(FOCUSED_AT, struct.pack('<2i', *at))
        for call in s.result(focused, 0 if by == 'on_half' else 10):
            if call[0] == 'start': s.begun = call[3] - 12, 6 - call[4]; assert at == (call[3], call[4]), 'the square starts beside the place that was focused'
        s.told.append(('focused at', at[0] - 12, 6 - at[1]))
    def he_turn(s, x, y): s.frames(); s.square(x, y) if s.answers['runs'] else None
    def he_let_go(s, what):
        s.menus()
        for at, on, off in ((HALF, 1, 0), (AF_ON, 2, 1)) if what == 'all' else ((HALF, 1, 0),) if what == 'half' else ((AF_ON, 2, 1),):
            if s.get(at) != on: continue
            s.put(at, off); s.call('on_end'); s.answers['runs'] *= not any(x[0] == 'end' for x in s.new())
    def he_af_l(s, on): s.put(AF_L, 1 + on)
    def he_mode(s, mode): s.put(FOCUS_MODE, mode); s.unsent = True
    def he_choose(s, chosen): s.put(CHOSEN, chosen); s.unsent = True
    def he_screen(s, number): s.screen = number
    def he_size(s, n): s.uc.mem_write(FRAME, bytes((n, n))); s.unsent = True
    def he_shape(s, columns): s.shape = columns, 12; s.unsent = True
    def he_dial(s, drive): s.put(DRIVE, drive); s.unsent = True
    def he_zoom(s, on): s.put(ZOOM, 3 * on)
    def he_face(s, on): s.put(FACES, on)
    def he_grid(s, fine): s.answers['all_points'] = fine
    def he_lens(s, on): s.answers['runs'] = 0                   # the follower is gone with the live view
    def he_lever(s, x, y):
        if s.get(HALF) == 1 or s.get(AF_ON) == 2 or s.get(AF_L) == 2: return
        s.put(POINT, x); s.put(POINT + 1, y); s.unsent = True
    def he_wait(s, ms, drawn):
        if not drawn: s.now += ms; return
        for _ in range(max(1, ms // 70)): s.frames(); s.draw(min(ms, 70)); s.random.random() < .8 and s.menus()
    def recompose(s):
        """Everything as it is when he uses it, and a lock let go beside its point."""
        for what, v in ('let_go', 'all'), ('af_l', 0), ('screen', 0x26), ('mode', 2), ('choose', 1), ('dial', 0x22), ('zoom', 0), ('face', 0): s.do(what, v)
        s.menus(); s.do('press', s.random.choice(('on_half', 'on_button')), True, False); s.do('wait', 200, True); s.do('turn', s.random.randrange(-50, 700), s.random.randrange(-50, 530)); s.do('let_go', 'all')
    def anything(s):
        r = s.random; pick = r.choice
        what = pick(('press',) * 5 + ('turn',) * 4 + ('let_go',) * 5 + ('wait',) * 5 + ('mode', 'mode', 'af_l', 'af_l', 'choose', 'screen', 'screen', 'size', 'shape', 'dial', 'zoom', 'face', 'grid', 'lens', 'lever'))
        s.do(what, *{'press': lambda: (pick(('on_half', 'on_half', 'on_button')), r.random() < .85, r.random() < .3), 'turn': lambda: (r.randrange(-50, 700), r.randrange(-50, 530)), 'let_go': lambda: (pick(('all', 'all', 'half', 'on')),),
                     'wait': lambda: (pick((1, 20, 60, 100, 200, 300, 1000, 5500)), r.random() < .8), 'mode': lambda: (pick((2, 2, 2, 5, 6, 0, 3, 1, 4, 9)),), 'af_l': lambda: (pick((0, 0, 1)),), 'choose': lambda: (pick((1, 1, 1, 0)),),
                     'screen': lambda: (pick((0x26, 0x26, 0xc9, 0xf7)),), 'size': lambda: (r.randrange(1, 6),), 'shape': lambda: (pick((24, 24, 16)),), 'dial': lambda: (pick((0x22, 0x22, 0x22, 0x2c)),), 'zoom': lambda: (pick((0, 0, 1)),),
                     'face': lambda: (pick((0, 0, 0, 1)),), 'grid': lambda: (r.randrange(2),), 'lens': lambda: (0,), 'lever': lambda: (r.randrange(-6, 7), r.randrange(-4, 5))}[what]())
    def rest(s, drawn):
        """He lets go of everything, and 6 s go by: as drawn, or with nothing drawn at all, where the next press must find it out by itself."""
        s.do('let_go', 'all'); s.do('af_l', 0)
        if drawn: s.do('wait', 6000, True)
        else: s.menus(); s.do('wait', 6000, False)
        s.menus()

LIVES = int(os.environ.get('LIVES', 150))
@pytest.mark.parametrize('part', range(4))
def test_at_rest_both_sides_have_the_same_point_whatever_he_did(part):
    """The invariant (ultratrack/docs/ultratrack-af-s.md): but for the time from letting go to the move, and a lock begun in it, the recording side's point is what the menus sent last; and a press at rest focuses there."""
    quick_ones = 0
    for seed in range(part, LIVES, 4):
        s = Life(seed)
        for round in range(8):
            if s.random.random() < .7: s.recompose()
            for _ in range(s.random.randrange(1, 10)): quick_ones += not s.even(); s.anything()
            drawn = s.random.random() < .7; s.rest(drawn)
            where = f'seed {seed}, round {round}: {s.told[-20:]}'
            if drawn: assert s.even(), where
            s.do('screen', 0x26); mode = s.get(FOCUS_MODE)
            if s.random.random() < .5: s.do('mode', s.random.choice((2, 5))); s.menus()
            s.do('press', s.random.choice(('on_half', 'on_button')), True, False)
            assert s.focused() == s.sent() and s.even(), where
            if s.get(FOCUS_MODE) == 2: assert s.focused() == (12 + s.get(POINT), 6 - s.get(POINT + 1)), where
            s.do('let_go', 'all'); s.do('wait', 300, True)
    assert quick_ones > LIVES                                  # there were such times

def test_the_firmware_s_own_limits():
    """Our way to them, without a word written to the point, against its own function with the point there (0xc1d8b0): each shape of the picture, size of the frame and grid, and the stand-in above."""
    segments = {0x40000: 'seg_060000.bin', 0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
    work = os.path.join(os.path.dirname(__file__), '..', 'work')
    if not all(os.path.exists(os.path.join(work, f)) for f in segments.values()): pytest.skip('the firmware is not in work/')
    limits = set()
    for shape in range(1, 13):
        c = Camera()
        for at, f in segments.items():
            with open(os.path.join(work, f), 'rb') as file: c.uc.mem_write(at, file.read())
        for name in set(CALLED) - {'way', 'picture', 'places', 'points', 'within'}: c.uc.mem_write(CALLED[name], struct.pack('<I', 0xe12fff1e))
        called = c.called; c.called = lambda name: None if name in ('way', 'picture', 'places', 'points', 'within') else called(name)
        c.put(0x119f2c2, shape); c.answers['all_points'] = 1; c.settings(); c.press(); c.follow()
        for size in range(1, 7):
            for x, y in (12, 6), (-12, -6), (10, -4), (-8, 6), (12, 1), (3, -6):
                c.uc.mem_write(FRAME, bytes((size, size))); c.uc.mem_write(POINT, struct.pack('<2b', x, y))
                for i, v in enumerate((0, OUT, OUT + 1, OUT + 2)): c.uc.reg_write(A.UC_ARM_REG_R0 + i, v)
                c.uc.mem_write(STACK, bytes(8)); c.uc.reg_write(A.UC_ARM_REG_SP, STACK); c.uc.reg_write(A.UC_ARM_REG_LR, END); c.uc.emu_start(CALLED['way'], END, count=200000)
                assert c.uc.reg_read(A.UC_ARM_REG_PC) == END; want = struct.unpack('<2b', c.uc.mem_read(OUT, 2))
                c.uc.mem_write(POINT, bytes(2)); c.square(320 + 22.4 * x, 240 - 22.4 * y); c.call('on_end'); assert c.recorded() == want, (shape, size, x, y)
                if (x, y) == (12, 6): limits.add((shape, size, *want))
    assert limits == {(shape, size, (8 if shape == 3 else 12) - size // 2, 6 - size // 2) for shape in range(1, 13) for size in range(1, 7)}          # 3 is 1:1; as the stand-in has it
