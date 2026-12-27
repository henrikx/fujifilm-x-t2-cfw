"""UltraTrack in the original's follower (ultratrack/follow/ultra.c behind ultratrack/follow/choose.c), chosen in the menu: every picture that comes to it there goes to the Python
too (ultratrack/sim/rebuild/anchor.py), and what the camera hands on has to be that. Needs ultratrack/follow/build.sh. The tracker alone: test_ultra_arm.py."""
import dataclasses, os, re, struct, sys
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE, arm_const as A
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, chase, follow_arm, session, ultra_arm
from session import World, frame_times
from test_follow_arm import FAST, START, TIMES, gone, places, sides, turn

BANDS = {'3:2': (27, 0), '16:9': (60, 0), '1:1': (27, anchor.SIDE)}

class Camera(follow_arm.Camera):
    """With the Python beside it."""
    def __init__(s, kind='neon', choice=1, shape='3:2', **kw):
        super().__init__(kind=kind, choice=choice, picture=shape if shape != '1:1' else '3:2', **kw)
        s.shape = shape
        if shape == '1:1':
            s.uc.mem_write(session.ASPECT, struct.pack('<HH', 1, 1))
        s.python, s.steps, s.out, s.searches_made = None, [], None, 0
        s.tuning = s.read(0x1025344, 'I')       # the factory adjustments
        def begins(uc, *_):
            s.python = anchor.Tracker((uc.reg_read(A.UC_ARM_REG_R0) / 16, uc.reg_read(A.UC_ARM_REG_R1) / 16), None, *BANDS[s.shape])
        def steps(uc, *_):
            at = struct.unpack('<4I', uc.mem_read(0x1c6dc24, 16))
            p = anchor.Pyramid.of({w: follow_arm.unpack422(uc.mem_read(a, w * w * 3 // 2), w) for a, w in zip(at, ultra_arm.WIDTHS)}, *BANDS[s.shape])
            s.steps.append(uc.reg_read(A.UC_ARM_REG_R0))
            s.out = s.python.step(p, s.steps[-1])
        def searches(*_):
            s.searches_made += 1
        for name, f in ('begin_tracker', begins), ('step_tracker', steps):
            s.uc.hook_add(UC_HOOK_CODE, f, begin=s.sym[name] & ~1, end=s.sym[name] & ~1)
        s.uc.hook_add(UC_HOOK_CODE, searches, begin=0x189d920, end=0x189d920)

    def live_frame(s, frame):
        """What the original reports is the Python's place, and the state goes to the choice of the points."""
        r = super().live_frame(frame)
        if s.state[4] and s.one_box():
            seen, x, y = s.out.state == anchor.LOCKED, int(s.out.x), int(s.out.y)
            band, side = BANDS[s.shape]             # the box of 31 pixels stays inside the picture
            x, y = min(max(x, side + 16), 639 - side - 16), min(max(y, band + 16), 479 - band - 16)
            assert abs(r.x - x) <= 1 and abs(r.y - y) <= 1 and r.lost != seen, (frame.time, r, s.out)
            assert (s.sure, s.missed) == (seen, not seen)
        return r

    def one_box(s):
        return s.read(s.sym['one_box'], 'B')

@pytest.mark.parametrize('picture', ['3:2', '16:9', '1:1'])
def test_the_camera_reports_where_the_python_sees_it(picture):
    c, w = Camera(shape=picture), World(3, 'hard', turn(.3), lambda t: (gone(t)[0] + .3 * t, gone(t)[1]))
    frames = [w.frame(t) for t in frame_times(900, 30)]
    if picture == '1:1':
        frames = [dataclasses.replace(f, image=sides(chase.to_ycc(f.image))) for f in frames]
    out = [c.live_frame(f) for f in frames]
    assert len(c.steps) >= len(out) and len(set(c.steps)) == len(c.steps) and len(c.starts) == 1
    assert any(r.lost for r in out) and not out[-1].lost and c.one_box() and not c.searches_made
    assert 4 not in c.result_codes

def test_lost_for_long_it_never_gives_up():
    c, w = Camera(), World(3, 'hard', turn(.13), lambda t: START if t < 100 else (-900, 0))
    out = [c.live_frame(w.frame(t)) for t in frame_times(1600, 30)]
    assert out[-1].lost and c.missed and c.following and len(c.starts) == 1 and 4 not in c.result_codes
    assert c.read(c.sym['square_side'], 'I') >> 8 & 1

def test_one_box_from_the_press_on_not_only_from_the_first_picture():
    """Else the first press after power-on begins with Fuji's group, until the follower has started."""
    for choice, area, drive, one in (1, 5, 0, 1), (0, 5, 0, 0), (1, 7, 0, 0), (1, 5, 0x2c, 0):
        c = Camera(choice=choice)
        c.write(session.AREA_MODE, 'B', area)
        c.write(follow_arm.DRIVE, 'B', drive)
        for before in 0, 1:
            c.write(c.sym['one_box'], 'I', before)
            c.write(c.sym['square_side'], 'I', 640 << 10 | 480 << 21)
            c.press((6, 3))
            assert c.one_box() == one and not c.starts, (choice, area, drive)
            assert not c.read(c.sym['square_side'], 'I') >> 10          # nor the place where the last press ended

@pytest.mark.parametrize('lost', [False, True])
def test_a_focus_scan_goes_on_where_the_subject_is(lost):
    c, w = Camera(), World(3, 'hard', turn(.5), lambda t: gone(t) if lost else START)
    out = places(c, w, frame_times(500, 30), {9: lambda c: c.new_start((6, 3))})
    assert len(c.starts) == (1 if lost else 2)
    assert lost or abs(out[-1][0] - w.frame(frame_times(500, 30)[-1]).x) < 8

@pytest.mark.parametrize('size', [3, 7, 12, 60])
@pytest.mark.parametrize('choice', [0, 1])
def test_a_large_subject_does_not_change_the_picture_at_a_focus_scan(choice, size):
    """The AF task tells how large the subject is, percent. After a focus scan the original then works on the picture 160 wide if that is more than 10, and ours knew only
    the one 320 wide: it left the frames to the original without a word (on a camera: 1 ms a frame, the square stood still)."""
    out = []
    for s in 0, size:
        c = follow_arm.Camera(kind='neon', choice=choice) if not choice else Camera()
        c.subject_size = s
        out.append(places(c, FAST, TIMES, {5: lambda c: c.new_start((6, 3))}))
        assert len(c.starts) == 2 and c.state[4] and c.working_size[0] == 320
        assert not choice or len(c.steps) >= len(TIMES) and not c.searches_made
    assert out[0] == out[1]

def test_a_new_press_begins_anew():
    c = Camera()
    places(c, FAST, TIMES, {5: lambda c: c.press((3, 3))})
    assert len(c.starts) == 2 and c.python.pressed == c.steps[5]

@pytest.mark.parametrize('choice', [0, 1])
def test_a_time_without_pictures_counts_a_quarter_of_a_second_at_most(choice):
    """The follower's own clock, which the choice of the points goes by (wait.c)."""
    c = follow_arm.Camera(kind='neon', choice=choice)
    at = c.sym['shared'] + 4 * (len(follow_arm.SHARED) + follow_arm.TOLD + 3 * follow_arm.READS + follow_arm.SEARCHES.index('clock'))
    f, times, clock = FAST.frame(TIMES[0]), [], []
    for ms in 0, 33, 33, 100, 249, 250, 251, 3000, 33, 60000, 33:
        times.append((times or [c.now + 100])[-1] + ms)
        c.live_frame(dataclasses.replace(f, time=times[-1]))
        clock.append(c.read(at, 'I'))
    assert [b - a for a, b in zip(clock, clock[1:])] == [min(b - a, 250) for a, b in zip(times, times[1:])]

def test_each_press_begins_from_nothing():
    """All of its memory is full of rubbish before a press: the same places."""
    out = []
    for rubbish in 0, 0xa5:
        c = Camera()
        def spoil(c):
            c.press((6, 3))
            c.uc.mem_write(c.sym['ULTRA'], bytes([rubbish]) * (c.sym['MARK_3'] - c.sym['ULTRA']))
            c.uc.mem_write(next(at for n, at in c.sym.items() if n.startswith('nothing')), bytes(1344))       # cleared at the start and never written
        out.append(places(c, FAST, TIMES, {6: spoil}))
    assert out[0] == out[1]

def test_from_one_to_the_other_and_back():
    """Each press follows by its own tracking, as if there had been no other; one box only with UltraTrack."""
    alone = [places(follow_arm.Camera(kind='neon', choice=k), FAST, TIMES) for k in (0, 1)]
    assert alone[0] != alone[1]
    c = Camera(choice=0)
    for choice in 0, 1, 0, 1, 1, 0:
        c.choose(choice)
        c.now += 500
        start = c.now + 100
        c.press((6, 3))
        out = [c.live_frame(dataclasses.replace(f, time=f.time + start)) for f in map(FAST.frame, TIMES)]
        assert [(r.x, r.y) for r in out] == [p[:2] for p in alone[choice]]
        assert c.one_box() == choice

@pytest.mark.parametrize('what', ['movie', 'recording', 'other area', 'face'])
def test_it_stays_out_of_the_way(what):
    """As Wide/Tracking does: the original's own places, and its boxes."""
    stock, c = session.Camera(), Camera()
    c.write(c.sym['one_box'], 'B', 1)               # from the press before
    for k in stock, c:
        if what == 'other area':
            k.write(session.AREA_MODE, 'B', 7)
        elif what == 'face':
            send = k._to_follower
            k._to_follower = lambda msg, p, send=send: send(msg, p[:0x3d] + b'\1' + p[0x3e:] if msg == 0x174a else p)
        elif k is c:
            k.write(*{'movie': (follow_arm.DRIVE, 'B', 0x2c), 'recording': (follow_arm.MOVIE_VIEW, 'B', 1)}[what])
        k.places = places(k, FAST, TIMES)
    assert stock.places == c.places and not c.steps and not c.state[4] and not c.one_box()

@pytest.mark.parametrize('at', [(0, 0), (12, 6), (0, 6)])
def test_a_press_on_the_outermost_points(at):
    c = Camera(point=at)
    places(c, World(3, 'hard', turn(.05), lambda t: session.point_xy(at)), frame_times(400, 30))
    assert c.state[4]

@pytest.mark.parametrize('choice', [0, 1])
def test_the_vector_unit_is_first_used_in_arm_code(choice):
    """It is off in a task until its first use, and turned on by the original's handler, made for ARM code: in the emulator Thumb code stopped there."""
    c, first = follow_arm.Camera(kind='neon', choice=choice) if not choice else Camera(), []
    def code(uc, at, size, _):
        w = bytes(uc.mem_read(at, 4))
        thumb = uc.reg_read(A.UC_ARM_REG_CPSR) >> 5 & 1
        a, b = struct.unpack('<2H', w)
        if not first and (thumb and size == 4 and (a & 0xef00 == 0xef00 or a & 0xff10 == 0xf900 or a & 0xff30 == 0xf920 or a & 0xee00 == 0xec00 or a & 0xef00 == 0xee00) and (a >> 8 & 0xef != 0xee or b >> 9 & 7 == 5)
                          or not thumb and b >> 8 in (0xee, 0xec, 0xed, 0xf2, 0xf3, 0xf4) and (b >> 12 == 15 or a >> 9 & 7 == 5)):
            first.append((hex(at), 'Thumb' if thumb else 'ARM'))
    c.uc.hook_add(UC_HOOK_CODE, code, begin=c.sym['CODE'], end=c.sym['CODE_END'])
    c.live_frame(FAST.frame(TIMES[0]))
    assert first and first[0][1] == 'ARM', first

EDGES = {'left': (-1, 0), 'right': (1, 0), 'top': (0, -1), 'bottom': (0, 1)}

def box_inside(c, shape):
    """The original scales the box without a sign, after taking the band off: below 0 it would be millions of pixels large (0x1892bb4, 0x189ffbc)."""
    band, side = BANDS[shape]
    box = struct.unpack('<8i', c.uc.mem_read(chase.RECTS, 32))
    return all(side <= v[0] < v[2] < 640 - side and band <= v[1] < v[3] < 480 - band for v in (box[:4], box[4:])), box

@pytest.mark.parametrize('shape', list(BANDS))
def test_the_box_stays_inside_the_picture(shape):
    """At and beyond each edge, seen or not."""
    c, at = Camera(shape=shape), [None]
    c.live_frame(FAST.frame(TIMES[0]))
    c.one_box = lambda: 0                           # the place is given here, not the Python's
    def give(*_):
        c.uc.mem_write(c.sym['tracker'], struct.pack('<3i', *at[0]))
    c.uc.hook_add(UC_HOOK_CODE, give, begin=c.sym['after_frame'] & ~1, end=c.sym['after_frame'] & ~1)
    band, side = BANDS[shape]
    t = int(TIMES[0])
    for dx, dy in EDGES.values():
        for beyond in -20, -15, 0, 40:
            for state in anchor.LOCKED, anchor.LOCKED + 1:
                t += 33
                at[0] = 16 * (320 + dx * (320 - side + beyond)), 16 * (240 + dy * (240 - band + beyond)), state
                c.live_frame(dataclasses.replace(FAST.frame(TIMES[0]), time=t))
                good, box = box_inside(c, shape)
                assert good and c.following, (at[0], box)

@pytest.mark.parametrize('choice', [0, 1])
@pytest.mark.parametrize('shape', list(BANDS))
def test_the_box_stays_inside_when_the_subject_leaves(shape, choice):
    for dx, dy in EDGES.values():
        c, w = Camera(shape=shape, choice=choice), World(3, 'hard', lambda t: (0, 0), lambda t: (START[0] + dx * .9 * t, START[1] + dy * .7 * t))
        for t in frame_times(700, 30):
            f = w.frame(t)
            c.live_frame(dataclasses.replace(f, image=sides(chase.to_ycc(f.image))) if shape == '1:1' else f)
            good, box = box_inside(c, shape)
            assert good, (choice, shape, (dx, dy), t, box)

def test_another_shape_of_the_picture_during_a_press_begins_anew():
    """Nothing kept fits the new one. Only here: the Python has one shape for its whole life."""
    c = Camera()
    places(c, FAST, TIMES[:6])
    begun = []
    c.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: begun.append((uc.reg_read(A.UC_ARM_REG_R0) >> 4, uc.reg_read(A.UC_ARM_REG_R1) >> 4)), begin=c.sym['begin_tracker'] & ~1, end=c.sym['begin_tracker'] & ~1)
    c.shape = '16:9'
    c.write(session.ASPECT, 'I', 9 | 16 << 16)
    out = [c.live_frame(FAST.frame(t)) for t in TIMES[6:]]
    assert len(begun) == 1 and not out[-1].lost and c.following

def test_the_originals_search_is_never_added():
    """The dearest later frame known takes 13.5 million instructions, the original's search up to 41."""
    c = Camera()
    places(c, World(3, 'hard', turn(.13), gone), frame_times(900, 30), {9: lambda c: c.new_start((6, 3))})
    assert len(c.steps) > 20 and not c.searches_made

LOOPS = {'detail_of', 'number_row', 'count_rows', 'count_row', 'two_rows', 'columns'}
WRITTEN = {                                      # outside of our own memory and the stack, by the follower and the choice of the points; docs/port.md has the list for all of our code
    'follower score': (0x1c759fc, 4), 'follower shift': (0x1c75aac, 8), 'follower lost': (0x1c75be8, 4), 'areas': (chase.RECTS, 48),
    'start place in the message': (0x1c6dc48, 8), 'subject size in the message': (0x1c6dc42, 1), 'result code': (0x1c75891, 1)}

REGISTERS = {f'r{i}': A.UC_ARM_REG_R0 + i for i in range(13)} | {'sl': A.UC_ARM_REG_R10, 'fp': A.UC_ARM_REG_R11, 'ip': A.UC_ARM_REG_R12, 'lr': A.UC_ARM_REG_LR}

def stores(kind='neon'):
    """{address: (register, register or None, shift, offset)} of the stores in the disassembly that are not to the stack; not those of the loops over pixels."""
    out, where = {}, ''
    with open(os.path.join(follow_arm.BUILT, kind + '.asm')) as f:
        lines = f.read().splitlines()
    for line in lines:
        if m := re.match(r'[0-9a-f]+ <(.+)>:', line):
            where = m[1]
        m = re.match(r' *([0-9a-f]+):\t[0-9a-f ]+\t(st\w*)(?:\.\w)?\t(.*)', line)
        if not m or where in LOOPS:
            continue
        if m[2].startswith('stm'):
            base = m[3].split(',')[0].strip('! ')
            if base != 'sp':
                out[int(m[1], 16)] = base, None, 0, 0
            continue
        base, more, post = re.search(r'\[(\w+)(?:, ([^\]]+))?\](.*)', m[3]).groups()
        if base == 'sp':
            continue
        index, shift, offset = None, 0, 0
        if more and more[0] == '#':
            offset = int(more[1:])
        elif more:
            index, *rest = more.split(', ')
            shift = int(rest[0].split('#')[1]) if rest else 0
        out[int(m[1], 16)] = base, index, shift, offset
    return out

@pytest.mark.parametrize('choice', [0, 1])
def test_what_it_writes_outside_of_its_own_memory(choice):
    """And the factory adjustments, which the camera has only once, are not touched. No hooks for memory: Unicorn goes wrong with them in Thumb code."""
    c, out, at = Camera(choice=choice), {}, stores()
    size = len(chase.tracker.factory_blob())
    before = bytes(c.uc.mem_read(c.tuning, size))
    def store(uc, pc, *_):
        base, index, shift, offset = at[pc]
        to = uc.reg_read(REGISTERS[base]) + offset + (uc.reg_read(REGISTERS[index]) << shift if index else 0) & 0xffffffff
        if not follow_arm.STATE <= to < follow_arm.STATE + follow_arm.STATE_LEN and abs(to - uc.reg_read(A.UC_ARM_REG_SP)) > 0x1000 and to & ~3 != c.sym['square_side']:
            out.setdefault(to, hex(pc))
    for pc in at:
        c.uc.hook_add(UC_HOOK_CODE, store, begin=pc, end=pc)
    places(c, World(3, 'hard', turn(.3), gone), frame_times(600, 30), {9: lambda c: c.new_start((6, 3)), 14: lambda c: c.press((6, 3))})
    assert bytes(c.uc.mem_read(c.tuning, size)) == before
    left = {hex(a): pc for a, pc in sorted(out.items()) if not any(k <= a < k + n for k, n in WRITTEN.values())}
    assert len(at) > 300 and out and not left, (len(at), left)
