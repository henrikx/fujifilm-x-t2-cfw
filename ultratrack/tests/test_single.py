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
          'kind': 0x1731c44, 'give': 0x1769a44, 'frame_message': 0x1875228, 'on': 0x15f28b4, 'send': 0x1731234, 'focus': 0x1634290, 'half': 0x15c69d4, 'let_go': 0x15c6a30, 'how': 0x14e2af4, 'sleep': 0xceed9c, 'begins': 0x15299f8, 'movable': 0x14dc5c8, 'single': 0xc19dd8, 'button': 0x15c723c, 'picture': 0xc198b0, 'places': 0xcfb518, 'points': 0xc19924, 'within': 0xc199ac}
FOCUS_MODE, POINT, HALF, AF_ON, AF_L, CHOSEN, DRIVE, MOVIE_VIEW, VALUE, FACES, ZOOM = 0x119f2bc, 0x119f2e8, 0x1193f76, 0x121ac55, 0x121ac56, 0x119357e, 0x119f25c, 0x1cfb269, 0x120d8a4, 0x1daea7c, 0x119f785
MESSAGE, RESULT, OUT, STACK, END = 0x1c6dc00, 0x1c00000, 0x2d00000, 0x2f00000, 0x2e00000
MARK, LEVER = 0x5afe, 0x33
ASKED, FOUND, REQUEST, OUTCOME = 0x1cf9cd0, 0x121a1d5, 0x1c10000, 0x10c7600
RECORDED, NEWEST, FOCUSED_AT, SENT, FRAME = 0x10cd5e4, 0x10c2fe0, 0x118bbe8, 0x1cd92f4, 0x119f2ea
RECORDER, EVENT = 0x1cf9b48, 0x120d8a0
AE_L, BUSY = 0x121ac57, 0x1218a7b
QUIET = 'movable', 'single', 'begins', 'how', 'sleep', 'runs', 'clock', 'kind', 'setting', 'all_points', 'give', 'frame_message', 'picture', 'places', 'points', 'within'

class Camera:
    def __init__(s, **changes):
        s.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM); uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)
        uc.mem_map(0, 0x3000000)
        uc.mem_write(0x24200, CODE)
        s.answers, s.calls, s.now, s.shape = {'runs': 0, 'kind': 0, 'setting': 0, 'all_points': 0, 'how': 0x202, 'movable': 1, 'single': 1}, [], 1000, (24, 12)
        s.free = 0
        for name, at in CALLED.items():
            uc.mem_write(at, struct.pack('<I', 0xe12fff1e))
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda uc, at, n, name: s.called(name), name, at, at)
        for at, v in ((FOCUS_MODE, 2), (HALF, 1), (AF_ON, 1), (AF_L, 1), (CHOSEN, 1), (DRIVE, 0x22), (POINT, 0)): s.put(at, v)
        for at, v in changes.values(): s.put(at, v)
        uc.mem_write(FRAME, b'\1\1')
        for k in 0, 1: s.put(RECORDED - 4 + 0x1fa0 * k + 0xe0, 1)            # SHUTTER AF is on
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
        if name == 'sleep':
            s.now += r[0]; s.free -= r[0]
            if s.free <= 0: s.put(RECORDER, 0)
        if name in ('half', 'let_go') and r[0] > OUT:           # our own half press: 2 pressed, 1 let go, and what the firmware's menus send
            what = struct.unpack('<3I', s.uc.mem_read(r[0], 12)); assert what == ((0xa4, 0x202, 0x20a0000) if name == 'half' else (0x20b0000, 0x15, 0)); s.calls.append(('ours', 1 + (name == 'half')))
            s.put(RECORDER, 4); s.free = 105
        elif name not in QUIET: s.calls.append((name, *r[:2 if name == 'event' else 4 if name == 'start' else 1]))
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
    def until(s, mark, ms=600):
        """The ui draws until it sends that."""
        for _ in range(ms // 50):
            sent = s.tick(50)[1]
            if sent: assert sent == [('event', LEVER, mark)]; return True
        return False
    def moved(s, key=0x21):
        """The menus' task takes our event. With AF-L or AE-L on the firmware's own way ends after the question (0x14dc4c0), and ours goes on itself."""
        s.put(VALUE, MARK, 'I'); on = s.call('lever_is_on', 0x31b, 0); s.new(); own = on == MARK
        locked = 2 in (s.get(AF_L), s.get(AE_L)); assert not own or locked
        if not own and (on != 2 or locked): return None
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

@pytest.mark.parametrize('taken', ('during', 'just after'))
def test_with_af_l_on_it_ends_when_the_button_is_let_go(taken):
    """The focus stays locked by the firmware; ours is over, and the point is moved at once."""
    c = locked(); c.square(400, 200)
    if taken == 'during': c.put(AF_L, 2)
    c.square(450, 155); assert [x[0] for x in c.let_go()] == ['end'] and c.uc.reg_read(A.UC_ARM_REG_R0) != 0x11; c.put(AF_L, 2)
    assert c.tick() == (1, []) and c.tick() == (1, [('event', LEVER, MARK)]) and c.moved() == (6, 4) and c.moved() is None
    for _ in range(9): assert c.tick() == (0, [])
    c.put(AF_L, 1); assert c.tick() == (0, []) and c.tick(300) == (0, []) and c.even()
@pytest.mark.parametrize('why', ('busy', 'movable', 'single'))
@pytest.mark.parametrize('lock', (AF_L, AE_L))
def test_with_af_l_or_ae_l_on_the_menus_other_reasons_not_to_move_it_count(why, lock):
    c = locked(); c.square(450, 155); c.put(lock, 2); c.asked()
    if why == 'busy': c.put(BUSY, 1)
    else: c.answers[why] = 0
    assert c.moved() is None; c.put(BUSY, 0); c.answers |= {'movable': 1, 'single': 1}; assert c.moved() == (6, 4)
@pytest.mark.parametrize('af_l', (1, 2))
@pytest.mark.parametrize('since', ('before', 'in the lock', 'let go'))
def test_with_ae_l_on_the_point_is_moved_all_the_same(af_l, since):
    """The firmware moves no point with the exposure locked. Ours does, also with one button for both: the locked exposure stays as it is (emulator, docs/ultratrack-af-s.md)."""
    c = Camera(); on = lambda now: now == since and (c.put(AE_L, 2), c.put(AF_L, af_l)); on('before'); assert c.result() == [START]; c.follow(); c.square(400, 200); on('in the lock'); c.square(450, 155)
    c.let_go(); on('let go'); assert c.recorded() == (6, 4) and c.tick() == (1, []) and c.tick() == (1, [('event', LEVER, MARK)]) and c.moved() == (6, 4)
    for _ in range(9): assert c.tick() == (0, [])
    c.put(AE_L, 1); c.put(AF_L, 1); assert c.tick() == (0, []) and c.tick(300) == (0, []) and c.even()
@pytest.mark.parametrize('elsewhere', (0xc9, 0xf7, 0x69, 0))
def test_let_go_in_playback_or_a_menu_with_af_l_on(elsewhere):
    def screen(ms): c.now += ms; c.call('single_screen', elsewhere); return c.new()
    for away, moves in (500, 1), (20000, 0):
        c = locked(); c.square(450, 155); c.put(AF_L, 2); c.let_go()
        assert screen(100) == [] and screen(away) == []; c.put(AF_L, 1); assert screen(70) == []
        assert sum(len(c.tick()[1]) for _ in range(3)) >= moves and (c.moved() == (6, 4)) == moves
def test_af_l_on_and_nothing_drawn_the_point_is_never_moved_late():
    for off in 0, 1:
        c = locked(); c.square(450, 155); c.put(AF_L, 2); c.let_go(); c.put(AF_L, 2 - off)
        assert c.tick(9000)[1] == [] and c.tick() == (0, []) and c.tick(200) == (0, []) and c.moved() is None

def test_let_go_before_the_frame_task_has_the_start():
    c = Camera(); c.result(); c.let_go(); c.follow(); c.square(450, 155)
    calls = [c.tick(50)[1] for _ in range(12)]
    assert calls[:3] == [[]] * 3 and [('stop', 0)] in calls and 2 <= sum(map(len, calls)) <= 3         # again if it still runs, not at every drawing
    c.answers['runs'] = 0; assert c.tick() == (1, []) and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
def test_the_same_with_af_l_on():
    c = Camera(); c.result(); c.put(AF_L, 2); assert [x[0] for x in c.let_go()] == ['end']; c.follow(); c.square(450, 155)
    calls = [c.tick(50)[1] for _ in range(12)]; assert calls[:3] == [[]] * 3 and [('stop', 0)] in calls
    c.answers['runs'] = 0; assert c.tick() == (1, []) and c.tick()[1] == [('event', LEVER, MARK)] and c.moved() == (6, 4)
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

def test_the_way_past_the_question_of_af_l():
    """on_lever goes back to where the firmware moves the point (0x144de78: r0 = 0x21, bl 0x14dc5f8, bl 0x13faaf0), and otherwise to where it came from."""
    for af_l, ae_l, on in (1, 1, 0), (2, 1, 0x18), (1, 2, 0x18), (2, 2, 0x18):
        c = locked(); c.square(450, 155); c.put(AF_L, af_l); c.put(AE_L, ae_l); c.let_go(); c.put(HALF, 0); assert c.until(MARK); c.put(VALUE, MARK, 'I')
        c.uc.reg_write(A.UC_ARM_REG_R0, 0x31b); c.uc.reg_write(A.UC_ARM_REG_SP, STACK); c.uc.reg_write(A.UC_ARM_REG_LR, END); c.uc.emu_start(SYM['on_lever'], END + on, count=20000)
        assert c.uc.reg_read(A.UC_ARM_REG_PC) == END + on and c.uc.reg_read(A.UC_ARM_REG_SP) == STACK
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
    """AF-ON during the half press, and the half press in the first moment of AF-ON, as ever. With AF-L, also with the exposure locked too, the lock is over, and a press asks where the point is about to be."""
    c = locked(); c.settings(); c.square(450, 155); assert c.press('on_button')[0] == (0, 0)
    c = locked(); c.settings(); c.square(450, 155); c.put(HALF, 0); c.put(AF_ON, 2); assert c.press()[0] == (0, 0)
    for ae_l in 1, 2: c = locked(); c.settings(); c.square(450, 155); c.put(AF_L, 2); c.put(AE_L, ae_l); c.let_go(); assert c.press()[0] == (6, 4)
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
        super().__init__(); s.random, s.told, s.events, s.ours, s.asks, s.back = random.Random(seed), [], [], False, 0, 0; s.put(SYM['square_side'], 20, 'I'); s.put(HALF, 0); s.screen, s.unsent, s.begun = 0x26, False, False
    def do(s, what, *more): s.told.append((what, *more)); return getattr(s, 'he_' + what)(*more)
    def draw(s, ms):
        s.now += ms; s.call('single_screen', s.screen)
        for call in s.new():
            if call[0] == 'event': s.events.append(call[2])
            elif call[0] == 'ours': s.note(call)
            elif call[0] == 'stop': s.answers['runs'] = 0
            elif call[0] == 'start': s.begun = call[3] - 12, 6 - call[4]
    def note(s, call):
        """Our own half press: pressed and let go in turn, and pressed only when nothing of his is held."""
        assert call == ('ours', 1 if s.ours else 2), (call, s.told[-20:]); s.ours = call[1] == 2
        if s.ours: assert s.get(HALF) != 1 and s.get(AF_ON) != 2 and s.get(AF_L) != 2 and s.get(FOCUS_MODE) == 2 and s.screen == 0x26; s.asks += 1; s.ask(0); s.back += s.get(RELEASE) == RETURN and not s.even()
    def menus(s):
        """The menus' task takes what is waiting for it."""
        if s.events and s.screen == 0x26:
            mark = s.events.pop(0)
            if mark == MARK: s.moved()
            else:
                s.put(VALUE, mark, 'I'); assert s.call('lever_is_on', 0x31b, 0) == 0
                for call in s.new(): s.note(call)
        if s.unsent: s.settings(); s.unsent = False
    def frames(s):
        """The frame task and the follower: the start is ours or none."""
        if s.begun: at, s.begun = s.begun, False; s.follow(pixels(at)); s.stood = at
    def he_press(s, by, focused, slow):
        if s.get(HALF) == 1 or s.get(AF_ON) == 2 or s.screen != 0x26: return
        s.menus(); s.frames(); s.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); s.call(by, REQUEST)
        if slow: s.now += 5; s.call('single_tick')              # the ui in between
        for call in s.new():
            if call[0] == 'ours': s.note(call)
        assert not s.ours, 'his press comes on top of ours'
        how = s.ask(0 if by == 'on_half' else 16, mode=s.get(FOCUS_MODE)); s.put(*((HALF, 1) if by == 'on_half' else (AF_ON, 2)))
        off = by == 'on_half' and (s.get(FOCUS_MODE), s.get(CHOSEN), s.get(ZOOM), s.get(DRIVE), s.get(FACES), s.get(RELEASE)) == (2, 1, 0, 0x22, 0, RETURN)
        if s.get(FOCUS_MODE): assert (how[0] == 0) == off, (how, s.told[-20:])
        if off: s.told.append('metered'); return
        at = struct.unpack('<2i', s.uc.mem_read(RECORDED + 0x1fa0 * s.get(NEWEST, 'I'), 8)); s.uc.mem_write(FOCUSED_AT, struct.pack('<2i', *at))
        for call in s.result(focused, 0 if by == 'on_half' else 10):
            if call[0] == 'start': s.begun = call[3] - 12, 6 - call[4]; assert at == (call[3], call[4]), 'the square starts beside the place that was focused'
        if s.get(RELEASE) == RETURN and s.get(FOCUS_MODE) == 2: assert at == (12 + s.get(POINT), 6 - s.get(POINT + 1)), ('FOCUS + RETURN: not at his own point', s.told[-20:])
        s.told.append(('focused at', at[0] - 12, 6 - at[1]))
    def he_picture(s):
        """A full press, which is a half press before: the recording side takes the picture while it is held."""
        s.he_press('on_half', True, False)
        if s.get(HALF) == 1:
            s.put(EVENT, 0x8046, 'I'); s.put(VALUE, 0x20d0001, 'I'); s.call('on_event')
            for call in s.new(): s.note(call)
    def he_turn(s, x, y): s.frames(); s.square(x, y) if s.answers['runs'] else None
    def he_let_go(s, what):
        s.menus()
        for at, on, off in ((HALF, 1, 0), (AF_ON, 2, 1)) if what == 'all' else ((HALF, 1, 0),) if what == 'half' else ((AF_ON, 2, 1),):
            if s.get(at) != on: continue
            s.put(at, off); s.call('on_end'); s.answers['runs'] *= not any(x[0] == 'end' for x in s.new())
    def he_af_l(s, on): s.put(AF_L, 1 + on)
    def he_ae_l(s, on): s.put(AE_L, 1 + on)
    def he_mode(s, mode): s.put(FOCUS_MODE, mode); s.unsent = True
    def he_release(s, value): s.put(RELEASE, value); s.unsent = True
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
        if s.get(HALF) == 1 or s.get(AF_ON) == 2 or 2 in (s.get(AF_L), s.get(AE_L)): return
        s.put(POINT, x); s.put(POINT + 1, y); s.unsent = True
    def he_seen(s, seen): s.put(SYM['square_side'], 20 | (not seen) << 8, 'I')
    def he_result(s, focused):
        if s.ours: assert s.result(focused, 0) == []
    def he_wait(s, ms, drawn):
        s.put(RECORDER, 0)
        if not drawn: s.now += ms; return
        for _ in range(max(1, ms // 70)): s.frames(); s.draw(min(ms, 70)); s.random.random() < .8 and s.menus()
    def recompose(s):
        """Everything as it is when he uses it, and a lock let go beside its point."""
        for what, v in ('let_go', 'all'), ('af_l', 0), ('ae_l', s.random.randrange(2)), ('screen', 0x26), ('mode', 2), ('choose', 1), ('dial', 0x22), ('zoom', 0), ('face', 0), ('release', s.random.choice((0, 2, 4, 4))), ('seen', True): s.do(what, v)
        s.menus(); s.do('press', s.random.choice(('on_half', 'on_button')), True, False); s.do('wait', 200, True); s.do('turn', s.random.randrange(-50, 700), s.random.randrange(-50, 530)); s.do('let_go', 'all')
    def anything(s):
        r = s.random; pick = r.choice
        what = pick(('press',) * 5 + ('picture',) * 2 + ('turn',) * 4 + ('let_go',) * 5 + ('wait',) * 5 + ('mode', 'mode', 'af_l', 'af_l', 'ae_l', 'choose', 'screen', 'screen', 'size', 'shape', 'dial', 'zoom', 'face', 'grid', 'lens', 'lever', 'release', 'seen', 'result', 'result'))
        s.do(what, *{'picture': lambda: (), 'press': lambda: (pick(('on_half', 'on_half', 'on_button')), r.random() < .85, r.random() < .3), 'turn': lambda: (r.randrange(-50, 700), r.randrange(-50, 530)), 'let_go': lambda: (pick(('all', 'all', 'half', 'on')),),
                     'wait': lambda: (pick((1, 20, 60, 100, 200, 300, 1000, 5500)), r.random() < .8), 'mode': lambda: (pick((2, 2, 2, 5, 6, 0, 3, 1, 4, 9)),), 'af_l': lambda: (pick((0, 0, 1)),), 'ae_l': lambda: (r.randrange(2),), 'choose': lambda: (pick((1, 1, 1, 0)),),
                     'screen': lambda: (pick((0x26, 0x26, 0xc9, 0xf7)),), 'size': lambda: (r.randrange(1, 6),), 'shape': lambda: (pick((24, 24, 16)),), 'dial': lambda: (pick((0x22, 0x22, 0x22, 0x2c)),), 'zoom': lambda: (pick((0, 0, 1)),),
                     'face': lambda: (pick((0, 0, 0, 1)),), 'grid': lambda: (r.randrange(2),), 'lens': lambda: (0,), 'seen': lambda: (r.random() < .8,), 'result': lambda: (r.random() < .7,), 'release': lambda: (pick((0, 1, 2, 2, 4, 4, 4)),), 'lever': lambda: (r.randrange(-6, 7), r.randrange(-4, 5))}[what]())
    def rest(s, drawn):
        """He lets go of everything, and 6 s go by: as drawn, or with nothing drawn at all, where the next press must find it out by itself."""
        s.do('let_go', 'all'); s.do('af_l', 0); s.do('ae_l', s.random.randrange(2))
        if drawn: s.do('wait', 6000, True)
        else: s.menus(); s.do('wait', 6000, False)
        s.menus()

LIVES = int(os.environ.get('LIVES', 150))
@pytest.mark.parametrize('part', range(4))
def test_at_rest_both_sides_have_the_same_point_whatever_he_did(part):
    """The invariant (ultratrack/docs/ultratrack-af-s.md): but for the time from letting go to the move, and a lock begun in it, the recording side's point is what the menus sent last; and a press at rest focuses there."""
    quick_ones = asks = back = 0
    for seed in range(part, LIVES, 4):
        s = Life(seed)
        for round in range(8):
            if s.random.random() < .7: s.recompose()
            for _ in range(s.random.randrange(1, 10)): quick_ones += not s.even(); s.anything()
            drawn = s.random.random() < .7; s.rest(drawn)
            where = f'seed {seed}, round {round}: {s.told[-20:]}'
            if drawn: assert s.even() and not s.ours, where
            s.do('screen', 0x26); mode = s.get(FOCUS_MODE)
            if s.random.random() < .5: s.do('mode', s.random.choice((2, 5))); s.menus()
            s.do('press', s.random.choice(('on_half', 'on_button')), True, False)
            assert (s.focused() == s.sent() or s.told[-1] == 'metered') and s.even(), where
            if s.get(FOCUS_MODE) == 2 and s.told[-1] != 'metered': assert s.focused() == (12 + s.get(POINT), 6 - s.get(POINT + 1)), where
            s.do('let_go', 'all'); s.do('wait', 300, True)
        asks += s.asks; back += s.back
    assert quick_ones > LIVES and (asks > LIVES / 8 if HIGHEST >= FOCUS else not asks) and (back > LIVES / 20 or HIGHEST < RETURN)                    # there were such times; without MOVE + FOCUS never a press of our own

# The menu's AF-S ON RELEASE
RELEASE, FOCUS, RETURN = 0x119357f, 2, 4

with open(os.path.join(BUILT, 'page.sym')) as f: HIGHEST = next(int(a, 16) for a, _, n in map(str.split, f) if n == 'HIGHEST')      # menu/page.S: 2 with MOVE + FOCUS in the list, 4 with FOCUS + RETURN too
@pytest.mark.parametrize('value', (0, 1, 3, 5, 0x7f, 0xff) + (FOCUS,) * (HIGHEST < FOCUS) + (RETURN,) * (HIGHEST < RETURN))
def test_anything_unknown_is_move_point(value):
    c = locked(x=(RELEASE, value)); c.square(450, 155); c.asked(); assert c.moved() == (6, 4) and c.tick(500) == (0, []) and c.tick(500) == (0, [])

SIDE = SYM['square_side']; ASK, END_IT = ('ours', 2), ('ours', 1)
class Focusing(Camera):
    """... with MOVE + FOCUS chosen."""
    def __init__(s, value=FOCUS, **kw):
        if value in (FOCUS, RETURN) and value > HIGHEST: pytest.skip('left out of this build')
        super().__init__(r=(RELEASE, value), **kw); s.put(HALF, 0); s.put(SIDE, 20, 'I')
    def lock(s, by='on_button', at=(450, 155), first=(320, 240)): s.press(by); s.follow(first); s.square(*at); s.tick()
    def event(s, mark=MARK):
        """The menus' task takes this event of ours."""
        s.put(VALUE, mark, 'I'); assert s.call('lever_is_on', 0x31b, 0) == 0; return s.new()
    def going(s, **kw):
        s.lock(**kw)
        if s.get(RELEASE) == RETURN: s.let_go()
        else: s.asked(); s.moved()
        assert s.until(MARK + 1); assert s.event(MARK + 1) == [ASK]; return s
    def ours_done(s, focused=True): return s.result(focused, 0)
    def nothing_left(s): return not s.until(0) and s.event(MARK + 1) == [] and s.event(MARK + 2) == [] and s.even()

@pytest.mark.parametrize('focused', (True, False))
def test_it_focuses_once_where_the_point_went(focused):
    c = Focusing().going(); assert c.of_menus() == (18, 2) and c.ask(0) == (2, True, 15) and c.recorded() == (6, 4)
    assert c.tick(200)[1] == [] and c.tick(900)[1] == []                # held as long as it searches
    assert c.ours_done(focused) == [] and c.until(MARK + 2) and c.event(MARK + 2) == [END_IT] and c.nothing_left()
def test_also_where_he_did_not_turn():
    c = Focusing(); c.lock(at=(322, 241)); c.let_go(); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK] and c.ours_done() == [] and c.until(MARK + 2)
def test_the_event_twice_asks_once_and_lets_go_once():
    c = Focusing().going(); assert c.event(MARK + 1) == []; c.ours_done(); c.tick(); assert c.event(MARK + 2) == [END_IT] and c.event(MARK + 2) == []
@pytest.mark.parametrize('value', (0, 1, 3, 5, 0xff))
def test_not_with_the_other_values(value):
    c = Focusing(value); c.lock(); c.let_go(); c.until(MARK) and c.moved(); assert c.nothing_left()
SHOT = 0x8046
def said(c, event=SHOT, which=0x20d0001): c.put(EVENT, event, 'I'); c.put(VALUE, which, 'I'); c.call('on_event'); assert c.new() == []
def test_after_a_half_press_alone_too():
    c = Focusing().going(by='on_half'); assert c.recorded() == (6, 4) and c.ours_done() == [] and c.until(MARK + 2) and c.event(MARK + 2) == [END_IT] and c.nothing_left()
    c = Focusing(); c.lock('on_half', at=(322, 241)); c.let_go(); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK]                       # nor turned
@pytest.mark.parametrize('ms', (None, 0, 100, 200))
def test_not_after_a_half_press_with_a_picture(ms):
    """Its word may come after he let go."""
    c = Focusing(); c.lock('on_half'); ms is None and said(c); c.let_go()
    if ms is not None:
        c.put(RECORDER, 4); c.now += ms; c.tick(1); said(c, 0x8042)
        for _ in range(9): c.tick(50)
        c.new(); c.put(RECORDER, 0)
    assert c.until(MARK) and c.moved() == (6, 4) and c.nothing_left()
    c.lock('on_half', at=(200, 330), first=pixels((6, 4))); c.let_go(); assert c.until(MARK) and c.moved() == (-6, -4) and c.until(MARK + 1) and c.event(MARK + 1) == [ASK]      # the next one without a picture
def test_under_af_on_a_picture_is_no_hindrance_as_before():
    c = Focusing(); c.lock(); said(c); c.asked(); c.moved(); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK]
def test_with_af_l_on_the_point_is_moved_and_nothing_focuses():
    c = Focusing(); c.lock(); c.put(AF_L, 2); c.asked(); assert c.moved() == (6, 4) and c.nothing_left()
    c.put(AF_L, 1); assert c.nothing_left()                             # nor when AF-L is let go
def test_with_ae_l_on_it_focuses_where_the_point_went():
    c = Focusing(); c.put(AE_L, 2); c.going(); assert c.recorded() == (6, 4) and c.ours_done() == [] and c.until(MARK + 2) and c.event(MARK + 2) == [END_IT] and c.nothing_left()
@pytest.mark.parametrize('side', (0, 20 | 1 << 8))
def test_also_when_the_subject_is_not_seen(side):
    """The square is white: where it last stood (2026-12-30)."""
    c = Focusing(); c.lock(); c.put(SIDE, side, 'I'); c.now += 3000; c.square(450, 155); c.asked(); assert c.moved() == (6, 4) and c.until(MARK + 1) and c.event(MARK + 1) == [ASK]
def test_some_frames_without_the_subject_are_no_loss():
    c = Focusing(); c.lock(); c.put(SIDE, 20 | 1 << 8, 'I'); c.now += 300; c.square(450, 155); c.asked(); assert c.moved() == (6, 4) and c.until(MARK + 1)
def test_not_long_after_he_let_go():
    c = Focusing(); c.lock(); c.asked(); c.now += 2100; c.moved(); assert c.nothing_left()
WRONG = ((AF_L, 2), (HALF, 1), (AF_ON, 2), (ZOOM, 3), (FOCUS_MODE, 5), (FOCUS_MODE, 0), (MOVIE_VIEW, 1), (DRIVE, 0x2c), (CHOSEN, 0), (FACES, 1), (POINT, 1), (RELEASE, 0))
@pytest.mark.parametrize('at, v', WRONG)
def test_not_when_something_has_changed(at, v):
    c = Focusing(); c.lock(); c.asked(); c.moved(); assert c.until(MARK + 1); c.put(at, v); assert c.event(MARK + 1) == [] and not c.until(0)
@pytest.mark.parametrize('at, v', WRONG)
def test_let_go_at_once_when_something_changes_during_it(at, v):
    c = Focusing().going(); c.put(at, v); assert c.until(MARK + 2, 50) and c.event(MARK + 2) == [END_IT] and not c.until(0)
def test_the_menus_note_later_that_he_let_go():
    c = Focusing(); c.lock(); c.put(AF_ON, 2); c.call('on_end'); c.answers['runs'] = 0; c.new(); c.tick(); c.tick(); c.put(AF_ON, 1)
    assert c.until(MARK) and c.moved() == (6, 4) and c.until(MARK + 1) and c.event(MARK + 1) == [ASK]
def test_a_press_before_the_ui_has_seen_the_end():
    c = Focusing(); c.lock(); c.let_go(); c.now += 20; c.press('on_button', focused=False); c.tick(); c.put(AF_ON, 1); assert c.until(MARK) and c.moved(); assert c.nothing_left()
def test_shutter_af_off_does_not_matter_to_ours():
    c = Focusing().going(); c.uc.mem_write(ASKED, bytes((0x3d, 0)) + bytes(9) + b'\2'); c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 3)); c.call('on_send', 6, REQUEST, 0x2c); assert c.get(REQUEST + 8, 'I') == 15
    c.new(); c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); c.call('on_half', REQUEST); c.uc.mem_write(ASKED, bytes((0x3d, 0)) + bytes(9) + b'\2'); c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 3)); c.call('on_send', 6, REQUEST, 0x2c); assert c.get(REQUEST + 8, 'I') == 3      # but his is his
@pytest.mark.parametrize('event, value, ends', ((5, 0, 1), (6, 0, 1), (0x2004, 0, 1), (0x33, 1, 1), (0x33, MARK, 0), (0x33, MARK + 1, 0), (0x33, MARK + 2, 0), (0x33, MARK + 3, 1), (0, 0, 0), (0x8033, 0, 0), (0x803e, 0x20a0000, 0), (0x801b, 0x20a0000, 0)))
def test_anything_he_does_ends_ours_first(event, value, ends):
    """The recording side loses what it is asked for in the middle of a press, and the menus would wait for the answer to playback for ever."""
    for since in 0, 90, 150, 600:
        c = Focusing().going(); now = c.now
        if since: c.ours_done(); c.tick(110); c.event(MARK + 2) == [END_IT]; c.now += since; c.free = 105 - since; c.put(RECORDER, 4 * (since < 105)); now = c.now
        c.put(EVENT, event, 'I'); c.put(VALUE, value, 'I'); c.call('on_event'); assert c.new() == [END_IT] * (ends and not since)
        if ends: assert c.get(RECORDER) == 0 and c.now - now == {0: 110, 90: 20}.get(since, 10); c.call('on_event'); assert c.now - now <= 110
        else: assert c.now == now
class Events(Focusing):
    """The menus' task and the recording side around our hook, as read in 0x140fd9c and seen in the emulator. Times in ms. The menus have a list of their own (0x120d8f0): from asking for something until ACCEPT
    (0x803e, whosever) all but that goes into it, and then comes out before what is in the mailbox. A press while AF-ON searches, a dial's setting is on its way, from the click to its COMPLETE (0x801b), or a
    picture is taken, they keep too, and forget it when it is let go before that is over; the full press only if it is there by then. A full press counts only once the half press is taken.
    AF_ON_KEY they make themselves of the button's event."""
    took, af, gap, busy, lost = 40, 60, 5, 30, False                # ours let go to its ACCEPT; AF-ON to its COMPLETE; a click to its ACCEPT, that to its COMPLETE; lost: ACCEPT never comes for ours
    shot, stuck = 325, False                                        # a full press to the menus' word that the next one may come; the recording side never gets through
    def __init__(s, ours=True, **kw):
        super().__init__(**kw); s.mail, s.list, s.made, s.seen, s.pictures, s.works, s.blocked, s.kept, s.half = [], [], [], [], [], [], None, [], None; s.event_of(TICK, 0, 0)
        if ours: s.going()
    def event_of(s, e, v, how): s.uc.mem_write(EVENT, struct.pack('<IIH', e, v, how)); s.uc.mem_write(RECEIVED, struct.pack('<2I', e | how, v))          # from the mailbox
    def send(s, after, *e): s.mail.append((s.now + after, *e, *(0,) * (3 - len(e)))); s.mail.sort(key=lambda x: x[0])
    def called(s, name):
        if name == 'event' and s.uc.reg_read(A.UC_ARM_REG_R0) == TICK and s.ticks != 'refused' and not any(x[1] == TICK for x in s.mail): s.send(0, TICK, 0)      # none while another one waits, 0xcf8a18
        if name == 'let_go' and s.uc.reg_read(A.UC_ARM_REG_R0) > OUT: s.works.append(s.now + 105); s.lost or s.send(s.took, ACCEPT, 0x20b0000); s.send(107, COMPLETE, 0x20b0000)
        super().called(name)
        if name == 'sleep' and s.works: s.recorder()
    ticks = None
    def recorder(s): s.works = [x for x in s.works if x > s.now]; s.put(RECORDER, 19 if s.works or s.stuck else 0)
    def event_now(s): return struct.unpack('<IIH', s.uc.mem_read(EVENT, 10))
    def asks(s, what, done, then=2): s.waits = True; s.works.append(s.now + done); s.send(then, ACCEPT, what << 16 | 1); s.send(done, COMPLETE, what << 16 | 1)
    waits = False
    def picture(s): s.pictures.append(s.now); s.blocked = 0x20d; s.send(s.shot, SHOT, 0x20d0001)
    def menus(s, e, v, how):
        """What the menus do with it."""
        press = not how and v != 0x100
        if e == DIAL and press: s.blocked = s.blocked or 0x20c; s.send(s.gap, ACCEPT, 0x20c0001); s.send(s.gap + s.busy, COMPLETE, 0x20c0001)
        if e == KEY: s.made.append((AF_ON_KEY, 0, how))
        if e == AF_ON_KEY and press: s.blocked = 0x217; s.asks(0x217, s.af)
        if e == ACCEPT and v == 0x20c0001: s.works.append(s.now + s.busy)
        if s.blocked and (e == COMPLETE and v == s.blocked << 16 | 1 or e == SHOT):
            s.blocked = None; kept, s.kept = s.kept, []
            for k in kept: s.half = 'asked' if k == 7 else s.half; k == 7 and s.asks(0x20a, 60)
            if 8 in kept: s.made.append((8, 0x110, 0))
        if e == 7 and press and v != 0x110: s.kept.append(7) if s.blocked else (s.asks(0x20a, 60), setattr(s, 'half', 'asked'))
        if e == ACCEPT and v == 0x20a0001 and s.half: s.half = 'taken'
        if e == 8 and press: s.kept.append(8) if 7 in s.kept else s.picture() if s.half == 'taken' else None
        if e == 7 and how: s.half, s.kept = None, []
    def through(s, keys=(), ms=1500, draws=False):
        """He does that, (after how many ms, event) or all at once; then so long until all is through. What the menus get of his, with the time."""
        for e in keys: s.send(*(e if len(e) == 4 else (0, *e)))
        end, first, drawn = s.now + ms, len(s.seen), s.now
        while s.now < end:
            if draws and s.now - drawn >= 70: drawn = s.now; s.call('single_tick')
            s.recorder(); s.put(KEPT, 0)
            if s.made and not s.waits: e = s.made.pop(0); s.uc.mem_write(EVENT, struct.pack('<IIH', *e))
            elif s.list and not s.waits: s.uc.mem_write(EVENT, s.list.pop(0)); s.put(KEPT, 1)
            elif s.mail and s.mail[0][0] <= s.now:
                s.event_of(*s.mail.pop(0)[1:])
                if s.waits:
                    if s.event_now()[0] != ACCEPT: s.list.append(bytes(s.uc.mem_read(EVENT, 12))); continue
                    s.waits = False
            else: s.now = min(end, s.mail[0][0] if s.mail else end, drawn + 70 if draws else end); continue
            s.call('on_event'); e = s.event_now()
            if 0 < e[0] < 0x8000 and e[1] != 0x110 and e[0] != AF_ON_KEY: s.seen.append((s.now, *e))
            s.menus(*e)
        s.new(); return s.seen[first:]
TICK, DIAL, KEY, AF_ON_KEY, ACCEPT, COMPLETE, SHOT, KEPT, RECEIVED = 0x8033, 0x24, 0x2024, 0x2012, 0x803e, 0x801b, 0x8045, 0x1217d00, 0x1d18fb4
FULL = [(7, 0, 0), (8, 0, 0)]; GONE = [(8, 0, 0x800), (7, 0, 0x800)]; AF_ON_DOWN = [(KEY, 0, 0)]; CLICK = [(DIAL, 0, 0)]
def his(seen): return [x[1:] for x in seen]
def at(ms, *events): return [(ms, *e) for e in events]
def many(n): return [(0x3020 + k, 0, 0) for k in range(n)]
TOOK = pytest.mark.parametrize('took', (2, 40, 74, 104))
@TOOK
@pytest.mark.parametrize('held', (20, 60, 200))
@pytest.mark.parametrize('before, af', (([], 60), (at(0, *CLICK), 60), (at(0, *AF_ON_DOWN), 60), (at(0, *AF_ON_DOWN), 300), (at(0, *CLICK * 3, *AF_ON_DOWN), 60)))
def test_a_picture_wherever_the_original_takes_one(took, held, before, af):
    """A full press held so long, after nothing, a click, AF-ON or both, 0 to 250 ms after them, during ours and without it. Lost before: AF-ON and then a full press 14 times of 21, a click 2 of 11."""
    for after in 0, 5, 40, 90, 130, 250:
        got = []
        for ours in False, True:
            c = Events(ours); c.took, c.af = took, af; keys = before + at(after, *FULL) + at(after + held, *GONE); now = c.now; seen = c.through(keys)
            assert his(seen) == [k[1:] for k in keys] and max(b[0] - now - k[0] for b, k in zip(seen, keys)) <= (130 if ours else 5); got.append(len(c.pictures))
        assert got[1] >= got[0], after
    assert held < 200 or af > 60 or got == [1, 1]
@TOOK
@pytest.mark.parametrize('held, between', ((70, 200), (80, 200), (60, 300), (100, 260)))
def test_the_second_of_two_pictures(took, held, between):
    """The menus keep the second press until the first picture is through, and forget it when it is let go before."""
    for ours in False, True:
        c = Events(ours); c.took = took; p = held + between; keys = at(0, *FULL) + at(held, *GONE) + at(p, *FULL) + at(p + held, *GONE); assert his(c.through(keys)) == [k[1:] for k in keys] and len(c.pictures) == 2
def test_all_he_does_comes_as_much_later():
    """... until he has done nothing for half a second. A key of the menus' own making and what the camera says don't wait."""
    c = Events(); now = c.now; keys = at(0, *FULL) + at(30, (DIAL, 0, 0)) + at(150, *GONE) + at(400, *CLICK) + at(850, *CLICK) + at(1360, *CLICK); late = [b[0] - now - k[0] for b, k in zip(c.through(keys, 2500), keys)]
    assert min(late[:-1]) >= 105 and max(late[:-1]) <= 120 and late[-1] == 0
    c = Events(); now, told, menus = c.now, [], c.menus; c.menus = lambda e, v, how: told.append((e, c.now - now)) or menus(e, v, how); c.through(at(0, *AF_ON_DOWN) + at(300, *CLICK) + at(310, (0x8045, 0, 0)))
    told = dict(told); assert told[AF_ON_KEY] - told[KEY] <= 1 and told[0x8045] <= 316 and told[DIAL] >= 405
def test_when_ours_was_let_go_already():
    """Not through: he waits for that. Through: nothing waits, and at the word for it ours is over."""
    for since, late in (0, 115), (50, 65), (100, 15), (108, 0), (700, 0):
        c = Events(); c.ours_done(); c.tick(110); assert c.event(MARK + 2) == [END_IT]; c.through(ms=since); now = c.now
        assert his(c.through(FULL)) == FULL and len(c.pictures) == 1 and c.pictures[0] - now <= late + 5
def test_nothing_waits_once_ours_is_through():
    c = Events(); c.through(CLICK); c.works.append(c.now + 900); c.recorder(); now = c.now; assert [x[0] for x in c.through(many(3))] == [now] * 3
@pytest.mark.parametrize('n', (1, 17, 39, 40, 41, 200))
def test_none_is_lost_and_none_overtakes(n):
    keys = [FULL[0], *many(n), FULL[1], *GONE]; c = Events(); assert his(c.through(keys)) == keys
@pytest.mark.parametrize('n', (1, 3, 40, 47))
def test_the_whole_event_comes_with_all_its_data(n):
    """0x50 bytes: how far the aperture ring or the focus ring was turned (0x4023, 0x4024, 0x200b) is behind value and how. Also when more came than may wait."""
    r = random.Random(n); c = Focusing().going(); c.new(); did = [struct.pack('<IIHH', e, 0, 0x800 * (k % 2), r.randrange(65536)) + r.randbytes(0x44) for k, e in zip(range(n), (0x4023, 0x4024, 0x200b, 7, 8, 0x33) * 9)]; came = []
    def take(what):
        c.uc.mem_write(EVENT, what); c.uc.mem_write(RECEIVED, what[:4] + what[4:8]); c.call('on_event'); c.new(); got = bytes(c.uc.mem_read(EVENT, 0x50))
        if struct.unpack('<I', got[:4])[0] < 0x8000: came.append(got)
    tick = struct.pack('<IIHH', 0x8033, 0, 0, 0xabcd) + r.randbytes(0x44)
    for e in did: c.now += 5; take(e)
    assert len(came) == max(0, n - 40)
    c.put(RECORDER, 0); take(struct.pack('<IIHH', ACCEPT, 0x20b0000, 0, 0) + r.randbytes(0x44))
    for _ in range(200): c.now += 5; take(tick)
    assert came == did
@pytest.mark.parametrize('key', (6, 0xd, 0xe, 0x2004, 0x202c))
def test_the_power_switch_comes_in_its_order_and_soon(key):
    """Behind the full press, or its picture is lost."""
    c = Events(); now = c.now; off = (key, 0, 0x800); seen = c.through(FULL + [off]); assert his(seen) == FULL + [off] and len(c.pictures) == 1 and seen[-1][0] - now <= 125
    c = Events(); now = c.now; seen = c.through([off]); assert his(seen) == [off] and seen[0][0] - now <= 120
def test_a_word_that_never_comes_is_not_waited_for_for_ever():
    c = Events(); c.lost = True; now = c.now; seen = c.through(CLICK * 3); assert his(seen) == CLICK * 3 and seen[-1][0] - now <= 520
def test_a_recording_side_that_does_not_answer_is_waited_for_two_seconds():
    c = Events(); c.lost = c.stuck = True; now = c.now; seen = c.through(CLICK, 3000); assert his(seen) == CLICK and seen[0][0] - now <= 2020
@pytest.mark.parametrize('draws', (False, True))
def test_without_a_tick_of_ours_any_event_goes_on_with_it(draws):
    """The firmware refuses ours when one waits already: that one, or the ui's, or the next event of any kind will do."""
    c = Events(); c.ticks = 'refused'; ticks = [(50 * k, TICK, 0, 0) for k in range(20)]; assert his(c.through(sorted(at(0, *FULL) + at(40, *GONE) + ticks, key=lambda e: e[0]))) == FULL + GONE
    c = Events(); c.ticks = 'refused'; c.through(FULL, 300); c.ticks = None; assert his(c.through([] if draws else [(0x8034, 0, 0)], draws=draws)) == FULL
@pytest.mark.parametrize('came, event', ((0x1d, 0x2011), (0x2011, 0x1d)))
def test_two_keys_that_a_setting_exchanges_are_still_his(came, event):
    c = Events(); c.through(FULL, 60); c.uc.mem_write(EVENT, struct.pack('<IIH', event, 0, 0)); c.uc.mem_write(RECEIVED, struct.pack('<2I', came, 0)); c.put(KEPT, 0); c.call('on_event'); assert c.event_now()[0] == TICK
    assert his(c.through()) == [*FULL, (event, 0, 0)]
def test_a_key_that_the_menus_make_themselves_ends_ours_too():
    c = Events(); c.made.append((0x204b, 0, 0)); now = c.now; assert his(c.through()) == [(0x204b, 0, 0)] and 105 <= c.seen[0][0] - now <= 115 and c.nothing_left()
@pytest.mark.parametrize('value', (FOCUS, RETURN))
def test_anything_in_any_order_comes_out_in_that_order(value):
    r = random.Random(5); every = [*FULL, *GONE, *AF_ON_DOWN, (KEY, 0, 0x800), (0xa, 0, 0), (0xa, 0, 0x800), *CLICK * 2, (6, 0, 0), *many(2)]
    for _ in range(150):
        c = Events(value=value); c.took, c.af = r.randrange(2, 105), r.choice((60, 300)); t, keys = 0, []
        for _ in range(r.randrange(1, 40)):
            t += r.choice((0, 0, 3, 30, 120)); keys.append((t, *(r.choice(every) if r.random() < .8 else (r.choice((TICK, 0x8034)), 0, 0))))
        assert his(c.through(keys, t + 1500)) == [e[1:] for e in keys if e[1] < 0x8000] and not c.list
def test_events_without_ours_are_as_ever():
    c = locked(); c.put(EVENT, 5, 'I'); c.put(RECORDER, 4); now = c.now; c.call('on_event'); assert c.now == now and c.new() == []
def test_not_while_the_recording_side_is_at_something():
    c = Focusing(); c.lock(); c.asked(); c.moved(); assert c.until(MARK + 1); c.put(RECORDER, 19); assert c.event(MARK + 1) == []
    c.put(RECORDER, 0); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK]
def test_a_press_waits_no_longer_than_that():
    c = Focusing().going(); c.free = 99999; c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); now = c.now
    c.call('on_half', REQUEST); assert c.new() == [END_IT, ('half', REQUEST)] and c.now - now <= 2010
def test_a_press_long_after_ours_does_not_wait():
    c = Focusing().going(); c.ours_done(); assert c.until(MARK + 2); c.event(MARK + 2); c.now += 2100; c.put(RECORDER, 9); now = c.now; c.press('on_half'); assert c.now == now
def test_no_result_for_a_long_time():
    c = Focusing().going(); assert not c.until(0, 3900) and c.until(MARK + 2, 200) and c.event(MARK + 2) == [END_IT] and c.nothing_left()
def test_in_playback_or_a_menu_the_ui_lets_go_itself():
    c = Focusing().going(); c.now += 70; c.call('single_screen', 0xc9); assert c.new() == [END_IT]; c.call('single_screen', 0xc9); assert c.new() == [] and c.nothing_left()
    c = Focusing(); c.lock(); c.asked(); c.moved()
    for _ in range(5): c.now += 100; c.call('single_screen', 0xf7); assert c.new() == []
def test_menus_that_do_not_take_the_event():
    c = Focusing().going(); c.ours_done(); sent = [x for _ in range(20) for x in c.tick(50)[1]]
    assert sent[-1] == END_IT and set(sent[:-1]) == {('event', LEVER, MARK + 2)} and c.nothing_left()
@pytest.mark.parametrize('by', ('on_half', 'on_button'))
@pytest.mark.parametrize('when', ('before', 'asked', 'result'))
def test_a_new_press_comes_first(by, when):
    c = Focusing(); c.lock(); c.asked(); c.moved(); assert c.until(MARK + 1)
    if when != 'before': assert c.event(MARK + 1) == [ASK]
    if when == 'result': c.ours_done(); c.tick()
    now = c.now; c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); c.call(by, REQUEST); his = ('half' if by == 'on_half' else 'button', REQUEST)
    assert [x for x in c.new() if x[0] != 'way'] == [END_IT] * (when != 'before') + [his]
    assert c.get(RECORDER) == 0 and c.now - now == (0 if when == 'before' else 110)       # sent when the recording side is through with ours
    assert c.event(MARK + 1) == [] and c.event(MARK + 2) == []
    if when == 'before': c.tick(); c.tick()
    c.put(HALF if by == 'on_half' else AF_ON, 1 + (by == 'on_button')); assert c.result(kind=0 if by == 'on_half' else 10) == [('start', 0, 0, 18, 2)]
def test_after_it_the_next_lock_is_as_ever():
    c = Focusing().going(); c.ours_done(); c.until(MARK + 2); c.event(MARK + 2); c.now += 700
    assert c.press('on_button') == ((6, 4), [('start', 0, 0, 18, 2)]); c.follow((450, 155)); c.square(320, 240); c.asked(); assert c.moved() == (0, 0) and c.until(MARK + 1)



def test_the_firmware_s_own_limits():
    """Our way to them, without a word written to the point, against its own function with the point there (0xc1d8b0): each shape of the picture, size of the frame and grid, and the stand-in above."""
    segments = {0x40000: 'seg_060000.bin', 0xb51000: 'seg_230000.bin', 0x13d4000: 'seg_440000.bin', 0x24b7000: 'seg_820000.bin'}
    work = os.path.join(os.path.dirname(__file__), '..', '..', 'work')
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

# ---- the colours (ultratrack/docs/ultratrack-af-s.md, "The colours")
ORANGE, RED = 0x0096ff, 0x0000e6                                        # red, green, blue from the low byte
ANSWERED, STATUS = 0x22e7b78, 0x10c7601                                 # the ui's word: 0x2000 searching, 1 there is an answer; the frame's byte: 1 failed, 2 good
def looking(half=1, af_on=1, word=0x80, done=0, status=0, **kw):
    """ULTRATRACK in AF-S with nothing followed: what single_tick() says of the firmware's frame."""
    c = Camera(**kw); c.put(HALF, half); c.put(AF_ON, af_on); c.put(ANSWERED, word, 'I'); c.put(FOUND, done); c.put(STATUS, status)
    return c.tick()[0]

@pytest.mark.parametrize('how, colour', [(dict(word=0x2000, status=2), ORANGE), (dict(word=0x2000, status=1), ORANGE), (dict(word=1, status=1), RED), (dict(word=1, status=2), 0), (dict(status=1), 0),
    (dict(half=0, af_on=2, done=1, status=2), ORANGE), (dict(half=0, af_on=2, done=2, status=1), RED), (dict(half=0, af_on=2, done=2, status=2), 0),
    (dict(half=0, word=1, status=1), 0), (dict(half=0, af_on=1, done=1, word=0x2000, status=1), 0)])                  # let go: whatever the bytes say
def test_the_frame_while_it_searches_and_when_it_gives_up(how, colour):
    assert looking(**how) == colour
@pytest.mark.parametrize('at, v', [(CHOSEN, 0), (FOCUS_MODE, 5), (FOCUS_MODE, 0), (ZOOM, 3), (MOVIE_VIEW, 1)])
def test_the_frame_is_the_firmware_s_where_ultratrack_is_not(at, v):
    assert looking(word=0x2000, c=(at, v)) == 0
@pytest.mark.parametrize('word', (1, 0x2000))
def test_a_half_press_that_does_not_focus_says_nothing(word):
    """SHUTTER AF off: the frame's byte is still that of the AF-ON before it, which found nothing. The firmware's own colour goes by it too, so it gets that of a frame without an answer (seen: 195, 195, 195)."""
    c = Camera(); c.put(HALF, 0)
    for parts, colour in (3, 0xc3c3c3), (15, RED if word == 1 else ORANGE), (3, 0xc3c3c3):
        c.uc.mem_write(ASKED, bytes((0x3d, 0)) + bytes(9) + b'\2'); c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, parts)); c.call('on_send', 6, REQUEST, 0x2c)
        c.put(HALF, 1); c.put(ANSWERED, word, 'I'); c.put(STATUS, 1); assert c.tick()[0] == colour
    c.put(RECORDED - 4 + 0x1fa0 * c.get(NEWEST, 'I') + 0xe0, 0); c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 15)); c.call('on_send', 6, REQUEST, 0x2c); assert c.tick()[0] == 0xc3c3c3       # AF-S asks for all the parts with SHUTTER AF off too
    for status in 0, 2: c.put(STATUS, status); assert c.tick()[0] == 0
@pytest.mark.parametrize('value, colour', ((0, 0), (2, 0), (4, 0xc3c3c3)))
def test_a_half_press_after_a_found_focus_is_not_green_with_focus_and_return(value, colour):
    """The byte is still that of AF-ON or ours, 2, and the firmware's frame would be green although the half press focused nothing. In the other two choices SHUTTER AF off is the camera's own, and so is its frame."""
    c = Focusing(value); c.put(HALF, 0); c.uc.mem_write(ASKED, bytes((0x3d, 0)) + bytes(9) + b'\2'); c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 3)); c.call('on_send', 6, REQUEST, 0x2c)
    c.put(HALF, 1); c.put(ANSWERED, 1, 'I'); c.put(STATUS, 2); assert c.tick()[0] == colour
    c.put(STATUS, 0); assert c.tick()[0] == 0
def test_the_square_in_the_lock_is_not_tinted():
    c = locked(); c.put(ANSWERED, 1, 'I'); c.put(STATUS, 2); assert c.tick()[0] == 1 and not c.get(SIDE, 'I') >> 9 & 1
def test_a_press_that_searches_before_the_point_has_moved_shows_where_it_searches():
    c = locked(); c.square(450, 155); c.asked(); c.put(HALF, 1); c.put(ANSWERED, 0x2000, 'I'); assert c.tick()[0] == ORANGE
def test_move_and_focus_is_orange_while_it_waits_and_runs():
    c = Focusing(); c.lock(); c.asked(); assert c.get(SIDE, 'I') >> 9 & 1                              # the square waits for the move
    c.moved(); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK] and c.tick()[0] == ORANGE
    c.ours_done(); assert c.tick()[0] == 0
def test_move_and_focus_that_finds_nothing_is_red_for_a_second():
    c = Focusing().going(); c.ours_done(False); assert c.tick(50)[0] == RED and c.until(MARK + 2) and c.tick()[0] == RED and c.event(MARK + 2) == [END_IT]
    c.put(STATUS, 1); c.put(ANSWERED, 1, 'I')
    for _ in range(9): assert c.tick(100)[0] == RED
    assert c.tick(120)[0] == 0 and c.tick(100)[0] == 0
@pytest.mark.parametrize('by', ('on_half', 'on_button', 'dial'))
def test_not_red_any_more_once_he_does_something(by):
    c = Focusing().going(); c.ours_done(False); c.until(MARK + 2); c.event(MARK + 2); assert c.tick()[0] == RED
    if by == 'dial': c.put(EVENT, DIAL, 'I'); c.put(VALUE, 0, 'I'); c.call('on_event')
    else: c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); c.call(by, REQUEST)
    c.new(); assert c.tick()[0] == 0
def test_a_found_focus_after_one_that_failed_is_not_red():
    c = Focusing().going(); c.ours_done(False); c.until(MARK + 2); c.event(MARK + 2); c.now += 700; c.lock(first=(450, 155), at=(320, 240)); c.asked(); c.moved(); assert c.until(MARK + 1) and c.event(MARK + 1) == [ASK]
    assert c.tick()[0] == ORANGE; c.ours_done(); assert c.tick()[0] == 0
def test_move_point_does_not_tint_the_square_let_go():
    c = locked(); c.square(450, 155); c.asked(); assert not c.get(SIDE, 'I') >> 9 & 1

PRESSED_AT = SYM['shared']

# ---- FOCUS + RETURN: the place at the subject is only the recording side's, and only for our own focus; the menus' point is never touched
SENT_WHERE = 0x1cd92c2
def pixel_of(c): side = c.get(SIDE, 'I'); return (side >> 10 & 0x7ff) / 2, (side >> 21) / 2
METERED = 'metered'
class Returning(Focusing):
    """... with FOCUS + RETURN chosen. home: his own point, in the middle or elsewhere."""
    def __init__(s, home=(0, 0), **kw):
        super().__init__(RETURN, **kw); s.home = home
        for k in (0, 1): s.put(POINT + k, home[k])
        s.settings(); s.settings()
    def lock(s, by='on_button', at=(450, 155), first=None): super().lock(by, at, first or pixels(s.home))
    def shot(s, event=0x8046): s.put(EVENT, event, 'I'); s.put(VALUE, 0x20d0001, 'I'); s.call('on_event'); assert s.new() == []
    def drawn(s, ms=1000):
        """The ui draws; ours is pressed and let go when it is asked for. What was sent of ours, and never an event that moves the point."""
        got = []
        for _ in range(ms // 50):
            s.put(RECORDER, s.busy)
            for e in s.tick(50)[1]:
                assert e[:2] == ('event', LEVER) and e[2] in (MARK + 1, MARK + 2), e
                for what in s.event(e[2]):
                    got.append(what)
                    if what == ASK: s.asked_at = s.asks_half(); s.tick(5); assert s.recorded() == s.asked_at; s.ours_done(s.finds)
        return got
    finds, busy, off = True, 0, True
    def follow(s, at=(320, 240)): s.put(SIDE, 20, 'I'); super().follow(at)                      # the follower writes the square of its own
    def press(s, by='on_half', focused=True):
        """Ours is let go first, if it is still at it."""
        s.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); s.call(by, REQUEST); assert s.new()[-1] == ('half' if by == 'on_half' else 'button', REQUEST)
        s.put(*((HALF, 1) if by == 'on_half' else (AF_ON, 2))); how = s.ask(0 if by == 'on_half' else 16); at = s.recorded()
        if by == 'on_half' and s.off: assert how[::2] == (0, 15) and how[1] == (s.get(OUTCOME) != 2 or s.get(AF_ON) != 2); return (at, METERED), []       # the shutter never focuses, and says so, unless AF-ON holds one
        assert how == AS_EVER; s.uc.mem_write(FOCUSED_AT, struct.pack('<2i', 12 + at[0], 6 - at[1])); return at, s.result(focused, 0 if by == 'on_half' else 10)
    def asks_half(s): s.ask(0); return s.recorded()
    def released(s, **kw): s.lock(**kw); s.let_go(); assert s.drawn() == [ASK, END_IT]; return s
    def searching(s): s.lock(); s.let_go(); assert s.until(MARK + 1) and s.event(MARK + 1) == [ASK] and s.asks_half() == (6, 4); return s
    def full(s, during=lambda: None, after=600):
        """A full press, held 80 ms. Where it focused."""
        at = s.press('on_half')[0]; assert at[1] == METERED and s.ask(1)[0] == 0; s.shot(); s.now += 80; during(); s.let_go(); assert s.drawn(after) == []; return at
    def point(s): return s.get(POINT), s.get(POINT + 1)
    def at_home(s): return s.point() == s.home == s.recorded() and s.even()
    def at_subject(s, where=(6, 4)): return s.point() == s.home and s.recorded() == where and s.tick()[0] == 1 and max(abs(a - b) for a, b in zip(pixel_of(s), pixels(where))) <= 1

HOMES = pytest.mark.parametrize('home, at, subject', (((0, 0), (450, 155), (6, 4)), ((-5, 3), (320, 240), (0, 0)), ((12, -6), (100, 100), (-10, 6))))
@HOMES
def test_it_focuses_at_the_subject_and_is_back_at_once(home, at, subject):
    c = Returning(home)
    for _ in range(3):                                                  # also after several times: the very place
        c.released(at=at); assert c.asked_at == subject and c.at_home() and c.tick(500)[0] == 0
        for by in 'on_half', 'on_half', 'on_button': assert c.press(by)[0] == ((home, METERED) if by == 'on_half' else home); c.put(HALF, 0); c.put(AF_ON, 1); c.call('on_end'); c.new(); c.answers['runs'] = 0; c.drawn(400); assert c.at_home()
        assert c.full() == c.full() == (home, METERED) and c.at_home()
def test_it_stands_at_the_subject_while_ours_searches_and_until_it_is_let_go():
    c = Returning().searching()
    for _ in range(40): assert c.at_subject() and c.tick(20) == (1, [])                   # as long as that takes
    c.ours_done(); assert c.at_subject(); assert c.tick(20)[1] == []; c.now += 100
    assert c.tick()[1] == [('event', LEVER, MARK + 2)] and c.event(MARK + 2) == [END_IT]; c.tick(20); assert c.recorded() == (0, 0) and c.tick(60) == (GREEN, []) and c.at_home()
def test_ours_that_never_gets_an_answer():
    c = Returning().searching(); c.drawn(5000); assert c.at_home() and c.drawn() == []
@HOMES
@pytest.mark.parametrize('ms', (0, 40, 90, 150, 200, 250, 400))
@pytest.mark.parametrize('by', ('on_half', 'on_button'))
def test_a_press_soon_after_letting_go_is_at_his_own_point(ms, by, home, at, subject):
    c = Returning(home); c.lock(at=at); c.let_go(); c.drawn(ms) if ms >= 50 else None; assert c.press(by)[0] == (home if by == 'on_button' else (home, METERED)) and c.recorded() == home
    by == 'on_button' and c.follow(pixels(home)); c.tick(); c.let_go(); c.drawn(); assert c.at_home()
@pytest.mark.parametrize('by', ('on_half', 'on_button'))
def test_a_press_while_ours_searches_ends_it(by):
    c = Returning().searching(); c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); c.call(by, REQUEST); assert c.new() == [END_IT, ('half' if by == 'on_half' else 'button', REQUEST)]
    c.put(*((HALF, 1) if by == 'on_half' else (AF_ON, 2))); assert c.ask(0 if by == 'on_half' else 16) == (AS_EVER if by == 'on_button' else (0, True, 15)) and c.recorded() == (0, 0); c.tick()
    c.put(HALF, 0); c.put(AF_ON, 1); assert c.drawn() == [] and c.at_home()
def test_the_shutter_never_focuses():
    """As with SHUTTER AF off: before any AF-ON, after a found focus and after none, half presses and pictures. No focus is held, so none is said to be: it is taken away, as in MF, and the shutter goes with priority on FOCUS too."""
    for outcome in 0, 1, 2:
        c = Returning(); c.put(OUTCOME, outcome)
        for what in HALF_PRESS, PICTURE, PICTURE, HALF_PRESS: assert c.ask(what) == (0, True, 15)
        assert c.ask(BUTTON) == AS_EVER and c.ask(PICTURE)[0] == 0                         # AF-ON pressed while the half press holds
def test_ours_focuses_whatever_the_shutter_does():
    c = Returning().searching(); assert c.ask(0) == AS_EVER; c.uc.mem_write(REQUEST, struct.pack('<3I', 1, 2, 3)); c.call('on_send', 6, REQUEST, 0x2c); assert c.get(REQUEST + 8, 'I') == 15
def test_the_af_task_is_told_that_shutter_af_is_on_only_for_ours():
    """0xd322c0: +0xe0 of the recording side's settings, 0 with OFF. A request of kind 0 finds nothing then."""
    record = 0x1c20000
    for on in 0, 1:
        c = Returning(); c.put(record + 0xe0, on); ask = lambda: c.call('on_shutter_af', record); assert ask() == on; c.lock(); c.let_go(); assert ask() == on
        assert c.until(MARK + 1) and ask() == on; c.event(MARK + 1); assert ask() == 1; c.ours_done(); assert ask() == 1; c.now += 110; c.tick(); c.event(MARK + 2); assert ask() == 1
        c.put(EVENT, 0x801b, 'I'); c.put(VALUE, 0x20b0000, 'I'); c.call('on_event'); assert ask() == on and c.get(record + 0xe0) == on
@pytest.mark.parametrize('at, v', ((FOCUS_MODE, 5), (FOCUS_MODE, 1), (FOCUS_MODE, 3), (ZOOM, 3), (DRIVE, 0x2c), (MOVIE_VIEW, 1), (CHOSEN, 0), (FACES, 1), (RELEASE, 0), (RELEASE, 2), (RELEASE, 1)))
def test_elsewhere_his_setting_counts(at, v):
    c = Returning(); c.put(OUTCOME, 2); c.ask(0); c.put(at, v)
    for what in HALF_PRESS, PICTURE: assert c.ask(what) == AS_EVER
def test_playback_drawn_while_af_on_holds_leaves_the_square():
    c = Returning(); c.lock(); c.now += 50; c.call('single_screen', 0xc9); c.new(); c.answers['runs'] = 0; c.new(); assert c.tick(400) == (1, [('start', 0, 0, 12, 6)])      # it goes on where it was
def test_af_on_again_that_finds_nothing_leaves_it_at_the_old_place():
    c = Returning(); c.released(); assert c.press('on_button', focused=False)[0] == (0, 0); c.tick(); c.put(AF_ON, 1); assert c.drawn() == [] and c.at_home()
def test_a_half_press_alone_never_moves_it():
    c = Returning(); c.press('on_half'); c.tick(); c.let_go(); assert c.drawn() == [] and c.at_home() and c.press('on_half')[0][0] == (0, 0)
def test_af_on_before_the_last_word_of_the_picture():
    """It is of the picture before: ours still focuses."""
    c = Returning(); c.press('on_half'); c.shot(0x8042); c.now += 60; c.let_go(); c.drawn(100)
    assert c.press('on_button')[0] == (0, 0); c.shot(0x8046); c.follow(); c.square(450, 155); c.tick(); c.let_go(); assert c.drawn() == [ASK, END_IT] and c.asked_at == (6, 4) and c.at_home()
def test_a_picture_under_af_on_and_nothing_focuses_on_letting_go():
    c = Returning(); c.lock(); c.put(FOUND, 2); c.put(OUTCOME, 2); c.uc.mem_write(REQUEST, struct.pack('<3I', 0x20a, 2, 0)); c.call('on_half', REQUEST); c.new(); c.put(HALF, 1); assert c.ask(0)[0] == 0 and c.ask(1)[0] == 0 and not c.shot()
    c.put(HALF, 0); c.call('on_end'); c.new(); c.drawn(200); c.square(460, 160); c.let_go(); assert c.drawn() == [] and c.at_home()
    assert c.press('on_half')[0][0] == (0, 0)
@pytest.mark.parametrize('screen', (0xc9, 0xf7))
@pytest.mark.parametrize('when', ('held', 'let go', 'searching'))
def test_playback_or_a_menu_brings_it_back(screen, when):
    c = Returning(); c.lock()
    if when != 'held': c.let_go()
    if when == 'searching': c = Returning().searching()
    c.now += 50; c.call('single_screen', screen); assert when == 'held' or c.recorded() == (0, 0); c.new()
    if when == 'held': c.let_go()
    c.now += 60; c.call('single_screen', screen); c.new(); assert c.drawn() == [] and c.at_home() and c.press('on_half')[0][0] == (0, 0)
@pytest.mark.parametrize('at, v', ((FOCUS_MODE, 5), (FOCUS_MODE, 0), (ZOOM, 3), (DRIVE, 0x2c), (MOVIE_VIEW, 1), (CHOSEN, 0), (RELEASE, 0), (RELEASE, 2)))
def test_the_focus_switch_and_the_like_bring_it_back(at, v):
    c = Returning().searching(); was = c.get(at); c.put(at, v); c.settings(); c.tick(); assert c.even(); assert c.drawn(300) == ([] if (at, v) == (RELEASE, FOCUS) else [END_IT]) and c.even() and c.point() == (0, 0)      # that one goes on searching at his own point
    c.put(at, was); c.settings(); assert c.drawn(300) == [] and c.at_home()
def test_playback_has_no_settings_of_shooting():
    """0x1cd92c2 is -1 there (emulator), and the first press out of it focused at the subject still."""
    c = Returning((3, -2)); c.lock(at=(450, 155)); c.let_go(); assert c.recorded() != (3, -2); c.put(SENT_WHERE, 0xffff, 'H')
    for _ in range(3): c.now += 60; c.call('single_screen', 0xc9); c.new()
    assert c.recorded() == (3, -2) and c.press('on_half')[0][0] == (3, -2)
    c = Returning(); c.lock(); c.let_go(); c.put(SENT_WHERE, 0xffff, 'H'); assert c.press('on_button')[0] == (0, 0)
def test_what_would_be_stored_is_his_own_place_all_the_time():
    c = Returning((3, -2)); c.lock(); assert c.sent() == (15, 8); c.let_go()
    for _ in range(40): c.drawn(50); c.settings(); assert c.point() == (3, -2) and c.sent() == (15, 8)
    assert c.at_home()
@pytest.mark.parametrize('to', ((1, 0), (-7, 5)))
def test_the_lever_s_place_counts(to):
    c = Returning().searching(); c.put(POINT, to[0]); c.put(POINT + 1, to[1]); c.settings(); c.home = to; assert c.drawn(300) == [END_IT] and c.at_home()
    assert c.press('on_half')[0][0] == to; c.let_go(); c.drawn(300); assert c.at_home(); c.released(at=(450, 155)); assert c.asked_at == (6, 4) and c.at_home()
def test_the_lever_steps_from_his_own_point():
    c = Returning((0, -1)).released(); c.put(VALUE, 1, 'I'); c.call('on_place', 0x21, OUT, OUT + 1, OUT + 2); c.new(); assert (c.get(OUT), c.get(OUT + 1)) == (0, 1)
def test_no_focus_found_and_it_is_back():
    c = Returning(); c.finds = False; c.released(); assert c.asked_at == (6, 4) and c.at_home() and c.drawn() == []
@pytest.mark.parametrize('side', (0, 20 | 1 << 8))
def test_subject_not_seen_and_it_focuses_where_the_square_last_stood(side):
    c = Returning(); c.lock(); c.put(SIDE, side, 'I'); c.now += 3000; c.square(450, 155); c.let_go(); assert c.drawn() == [ASK, END_IT] and c.asked_at == (6, 4) and c.at_home()
    c = Returning(); c.lock(); c.put(SIDE, side, 'I'); c.now += 3000; c.square(450, 155); c.let_go(); assert c.press('on_half')[0][0] == (0, 0)
def test_not_turned_it_focuses_where_the_point_is():
    c = Returning(); c.lock(at=(322, 241)); c.let_go(); assert c.drawn() == [ASK, END_IT] and c.asked_at == (0, 0) and c.at_home()
def test_with_af_l_on_nothing_focuses_and_it_is_back():
    c = Returning(); c.lock(); c.put(AF_L, 2); c.let_go(); assert c.drawn() == [] and c.at_home() and c.full()[0] == (0, 0) and c.at_home()
def test_with_ae_l_on_it_focuses_and_is_back():
    c = Returning(); c.put(AE_L, 2); c.released(); assert c.asked_at == (6, 4) and c.at_home()
def test_a_face_and_continuous_af_never_move_it():
    c = Returning(f=(FACES, 1)); assert c.press('on_button')[1] == []; c.let_go(); assert c.drawn() == [] and c.at_home()
    c = Returning(); c.put(FOCUS_MODE, 5); c.settings(); assert c.press('on_button')[1] == []; c.let_go(); assert c.drawn() == [] and c.even()
GREEN = 0x00c300                                                        # the firmware's own, as test_square.py has it
def side_colour(c):
    """What square/ makes of the word: bit 31 red, 8 white, 9 orange."""
    side = c.get(SIDE, 'I'); return 'red' if side >> 31 else 'white' if side >> 8 & 1 else 'orange' if side >> 9 & 1 else 'green'
def ended(focused=True, home=(0, 0), **kw):
    """Ours has its answer and is let go."""
    c = Returning(home, **kw).searching(); c.tick(); assert side_colour(c) == 'orange'; c.ours_done(focused); assert c.tick(50)[0] == 1 and side_colour(c) == ('green' if focused else 'red') and c.recorded() == (6, 4)
    c.now += 60; c.tick(1); assert c.event(MARK + 2) == [END_IT]; return c
def test_found_the_frame_at_his_own_point_is_green_for_half_a_second():
    c = ended(); assert [c.tick(50)[0] for _ in range(9)] == [GREEN] * 9 and c.at_home(); assert c.tick(60)[0] == 0 and c.tick()[0] == 0 and c.at_home()
def shows_where_it_searched(c): return c.tick(50)[0] == 1 and side_colour(c) == 'red' and max(abs(a - b) for a, b in zip(((c.get(SIDE, 'I') >> 10 & 0x7ff) / 2, (c.get(SIDE, 'I') >> 21 & 0x3ff) / 2), pixels((6, 4)))) <= 1
def test_nothing_found_red_is_shown_where_it_searched_and_not_at_his_point():
    c = ended(False); assert all(shows_where_it_searched(c) and c.at_home() for _ in range(19)); assert c.tick(60)[0] == 0 and c.tick()[0] == 0        # the point itself is back at once
@pytest.mark.parametrize('focused', (True, False))
@pytest.mark.parametrize('odd', (0, 1))
def test_drawn_in_the_same_millisecond_as_ours_is_let_go(focused, odd):
    c = Returning().searching(); c.ours_done(focused); c.now += 200 + (c.now + odd) % 2; assert c.event(MARK + 2) == [END_IT]; c.tick(0); assert c.tick(0)[0] == (GREEN if focused else 1) and (focused or side_colour(c) == 'red')
def test_no_answer_at_all_shows_nothing():
    c = Returning().searching(); c.drawn(4200); assert c.tick(20) == (0, []) and c.at_home()
@pytest.mark.parametrize('focused', (True, False))
@pytest.mark.parametrize('event', ((5, 0), (0x2004, 0), (0x33, 1), (0x2011, 0)))
@pytest.mark.parametrize('drawn', (True, False))
def test_anything_he_does_ends_the_showing_at_once(focused, event, drawn):
    """... and is not late for it: the menus get it as it is, once ours is through."""
    c = ended(focused); c.tick(20) if drawn else None; c.put(EVENT, 0x801b, 'I'); c.put(VALUE, 0x20b0000, 'I'); c.call('on_event'); c.new(); assert c.tick(100)[0] != 0
    now = c.now; c.put(EVENT, event[0], 'I'); c.put(VALUE, event[1], 'I'); c.uc.mem_write(RECEIVED, struct.pack('<2I', *event)); c.call('on_event')
    assert c.now == now and c.get(EVENT, 'I') == event[0] and c.new() == [] and c.tick(1)[0] == 0 and c.at_home()
@pytest.mark.parametrize('focused', (True, False))
@pytest.mark.parametrize('by', ('on_half', 'on_button'))
def test_a_press_ends_the_showing_and_is_at_his_own_point(focused, by):
    c = ended(focused); c.tick(100); now = c.now; at = c.press(by)[0]; assert at == (((0, 0), METERED) if by == 'on_half' else (0, 0)) and c.now - now <= 110 and c.even(); c.put(HALF, 0); c.put(AF_ON, 1); c.call('on_end'); c.answers['runs'] = 0; c.new()
    assert c.tick(1)[0] == 0 and c.tick(50)[0] == 0
@pytest.mark.parametrize('focused', (True, False))
def test_an_answer_that_comes_after_he_pressed_shows_nothing(focused):
    c = Returning().searching(); c.tick(); c.put(RECORDER, 4); c.put(EVENT, 0x2004, 'I'); c.put(VALUE, 0, 'I'); c.uc.mem_write(RECEIVED, struct.pack('<2I', 0x2004, 0)); c.call('on_event'); assert c.new()[0] == END_IT
    c.ours_done(focused); assert c.tick(20)[0] == 0; c.put(RECORDER, 0); c.now += 110; c.put(EVENT, 0x803e, 'I'); c.put(VALUE, 0x20b0000, 'I'); c.call('on_event'); assert c.tick(20)[0] == 0 and c.at_home()
def test_move_and_focus_is_not_green_afterwards():
    c = Focusing().going(); c.ours_done(); c.until(MARK + 2); c.event(MARK + 2); assert c.tick()[0] == 0
@pytest.mark.parametrize('at, v', ((FOCUS_MODE, 5), (ZOOM, 3), (CHOSEN, 0), (MOVIE_VIEW, 1)))
@pytest.mark.parametrize('focused', (True, False))
def test_nothing_is_shown_where_ultratrack_is_not(at, v, focused):
    c = ended(focused); c.tick(20); c.put(at, v); assert c.tick()[0] == 0

def measured(c, off, depth=10, searching=0):
    c.call('colour_measured', off & 0xffffffff, depth, searching); return c.call('square_orange')
NONE = -2 ** 31
def test_af_c_orange_over_two_depths_twice_and_green_under_about_one():
    c = Camera()
    assert measured(c, 3) == 0 and measured(c, 21) == 0 and measured(c, 3) == 0                        # one far one alone
    assert measured(c, -21) == 0 and measured(c, 25) == 1                                             # twice
    assert measured(c, 15) == 1 and measured(c, -13) == 1 and measured(c, 12) == 0                    # between the two it stays
    assert measured(c, 15) == 0 and measured(c, 20) == 0
def test_af_c_a_search_is_orange_until_something_is_in_focus():
    c = Camera(); assert measured(c, 0) == 0 and measured(c, NONE) == 0 and measured(c, NONE, searching=1) == 1 and measured(c, NONE) == 1 and measured(c, 15) == 1 and measured(c, 0) == 0
    assert measured(c, 30) == 0 and measured(c, NONE) == 0 and measured(c, 30) == 1 and measured(c, NONE) == 1
def test_af_c_a_new_press_waits_for_its_focus():
    c = Camera(); assert measured(c, 0) == 0
    c.put(PRESSED_AT, c.get(PRESSED_AT, 'I') + 2, 'I'); assert c.call('square_orange') == 1 and measured(c, NONE) == 1 and measured(c, 1) == 0
