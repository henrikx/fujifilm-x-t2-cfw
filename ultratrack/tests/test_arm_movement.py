"""Movement prediction as ARM code against the Python prototype (ultratrack/sim/arm_movement.py, arm/). Needs arm/build.sh."""
import dataclasses, os, struct, sys
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as A
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import arm_movement, chase, fw, session, variants
from session import World, frame_times, point_xy
from arm_movement import Camera

START = point_xy((6, 3))
SHAPE, KIND, IMAGE, FOLLOWER = 0x1c75c0c, 0x1c75ce0, 0x1c6dc28, chase.STATE

def world(cam, subj=None, kind='plain', seed=0, **kw):
    return World(seed, kind, cam, subj or (lambda t: START), **kw)

class Direct:
    """The two C functions called directly with a 160 wide image."""
    def __init__(s, shape=2, kind=2):
        s.c = Camera()
        s.sym = s.c.symbols
        s.c.write(SHAPE, 'B', shape)
        s.c.write(KIND, 'B', kind)
        s.c.write(IMAGE, 'I', chase.IMAGES)
        s.c.uc.mem_write(FOLLOWER, struct.pack('<ii', 320, 240))
        s.area(150, 110)

    def area(s, left, top, side=16):
        """The last match, working pixels."""
        s.c.uc.mem_write(chase.RECTS + 32, struct.pack('<4i', left, top, left + side - 1, top + side - 1))

    def call(s, name, luma, lost=0, score=0):
        img = np.stack([luma, np.full_like(luma, 99), np.full_like(luma, 7)], 2)
        s.c.uc.mem_write(chase.IMAGES, chase.pack422(img))
        s.c.write(chase.LOST_COUNT, 'i', lost)
        s.c.write(chase.STATE + 0x20, 'i', score)
        s.c.uc.mem_write(session.SHIFT, struct.pack('<ii', 77, -77))
        s.c.call(s.sym[name], *((chase.STATE, chase.RECTS) if name == 'movement_search' else ()))
        return s.c.total

    def shift(s):
        return s.c.read(session.SHIFT, 'i'), s.c.read(session.SHIFT + 4, 'i')

def python(a, b, rows=slice(7, 113), columns=slice(None)):
    m = variants.Movement()
    return tuple(int(v) // 4 for v in m.estimate(*(x[rows, columns].astype(np.float32) for x in (a, b))))

def scene(seed, noise=0, blur=5):
    """Luma texture larger than the picture."""
    rng = np.random.default_rng(seed)
    a = rng.normal(0, 1, (400, 500))
    for axis in (0, 1):
        a = sum(np.roll(a, k, axis) for k in range(blur))
    a = 120 + 40 * a / a.std()
    return lambda x, y: np.clip(a[140 + y:260 + y, 170 + x:330 + x] + rng.normal(0, 1, (120, 160)) * noise, 0, 255).astype(np.uint8)

def test_places_are_empty_and_nothing_points_to_them():
    base, d = arm_movement.image()
    sym = arm_movement.symbols()
    assert not any(d[sym['CODE'] - base:sym['CODE_END'] - base]) and not any(d[sym['STATE'] - base:sym['STATE_END'] - base])
    for seg in fw.segs:                                         # words, movw/movt pairs, branches from code
        for first, end in arm_movement.PLACES:
            inside = lambda v: v[(v >= sym[first]) & (v < sym[end])]
            assert not len(inside(seg.w)) and not len(inside(seg.ptr[:, 0])), (seg.name, first)
            if first == 'CODE':
                assert not len(inside(seg.calls[:, 0])), seg.name

def test_only_the_hooks_and_the_empty_places_change():
    base, d = arm_movement.image()
    changed = {a: len(b) for a, b in arm_movement.patches().items()}
    assert changed.pop(0x189d91c) == changed.pop(0x1893c84) == 4
    (a, n), = changed.items()
    assert 0x13d4100 <= a and a + n <= 0x13d5000

@pytest.mark.parametrize('noise', [0, 4])
@pytest.mark.parametrize('dx,dy', [(0, 0), (1, 0), (0, -1), (30, -12), (-59, 29), (60, -30)])
def test_estimate_is_the_same_as_in_python(dx, dy, noise):
    s, m = scene(3, noise), Direct()
    a, b = s(0, 0), s(dx, dy)
    m.call('movement_start', a)
    got = m.call('movement_search', b)
    assert got == python(a, b)
    assert abs(got[0] + dx) <= 1 and abs(got[1] + dy) <= 1

@pytest.mark.parametrize('dx,dy', [(75, 45), (-120, 0), (0, 60)])
def test_a_movement_beyond_the_limit_is_not_guessed(dx, dy):
    """Python takes some shift within the limit."""
    s, m = scene(3), Direct()
    m.call('movement_start', s(0, 0))
    assert m.call('movement_search', s(dx, dy)) == (0, 0)

def test_estimate_on_random_pictures():
    m = Direct()
    rng = np.random.default_rng(5)
    same = 0
    for k in range(40):
        s = scene(k, noise=rng.choice([0, 2, 10]), blur=int(rng.integers(1, 30)))
        a, b = s(0, 0), s(*(int(v) for v in rng.integers((-60, -30), (61, 31))))
        m.call('movement_start', a)
        got = m.call('movement_search', b)
        same += got == python(a, b)
        assert got in (python(a, b), (0, 0)), k                 # the second: not alike enough, after a jump of up to a third of the picture
    assert same >= 30

@pytest.mark.parametrize('level', [0, 16, 255])
def test_flat_picture_gives_zero(level):
    m, a = Direct(), np.full((120, 160), level, np.uint8)
    m.call('movement_start', a)
    assert m.call('movement_search', a) == (0, 0) and m.shift() == (0, 0)
    assert m.call('movement_search', 255 - a) == (0, 0)         # only the brightness changes

@pytest.mark.parametrize('noise', [.25, 1, 2.5])                 # of the 160 wide image: a quarter of the live image's
def test_noise_on_a_plain_wall_gives_zero(noise):
    """Python takes any shift here, up to the largest."""
    m, rng, shade = Direct(), np.random.default_rng(1), 100 + 10 * np.mgrid[0:120, 0:160][1] / 160
    a = [np.round(shade + rng.normal(0, noise, shade.shape)).astype(np.uint8) for _ in range(8)]
    m.call('movement_start', a[0])
    assert all(m.call('movement_search', b) == (0, 0) for b in a[1:])
    assert max(abs(v) for b, c in zip(a, a[1:]) for v in python(b, c)) > 10

def test_faint_detail_is_still_followed():
    rng = np.random.default_rng(2)
    s = scene(6)
    f = lambda x, y: np.round(100 + (s(x, y) - 120.) * .1 + rng.normal(0, .5, (120, 160))).astype(np.uint8)       # spread 4 levels
    m, a, b = Direct(), f(0, 0), f(12, -5)
    m.call('movement_start', a)
    assert m.call('movement_search', b) == (-12, 5)

def test_extreme_values_do_not_overflow():
    a = np.zeros((120, 160), np.uint8)
    a[:, 80:] = 255
    for one, two in ((a, 255 - a), (a, a[:, ::-1]), (a[:, ::-1], a)):
        m = Direct()
        m.call('movement_start', one)
        assert m.call('movement_search', two) in (python(one, two), (0, 0))
    b = np.zeros((120, 160), np.uint8)
    b[60:] = 255
    m = Direct()
    m.call('movement_start', b)
    assert m.call('movement_search', 255 - b) in (python(b, 255 - b), (0, 0))

@pytest.mark.parametrize('shape,rows,columns', [(1, slice(16, 105), slice(None)), (2, slice(7, 113), slice(None)),
                                                (3, slice(7, 113), slice(28, 132)), (0, slice(7, 113), slice(None))])
def test_black_bands_do_not_count(shape, rows, columns):
    s, m = scene(8), Direct(shape)
    def banded(x, y):
        a = np.zeros((120, 160), np.uint8)
        a[rows, columns] = s(x, y)[rows, columns]
        return a
    a, b = banded(0, 0), banded(20, -9)
    m.call('movement_start', a)
    assert m.call('movement_search', b) == python(a, b, rows, columns) == (-20, 9)

def test_movement_adds_up_while_lost_and_starts_anew_after_a_match():
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    assert m.call('movement_search', s(10, 0), lost=0) == (-10, 0)
    assert m.call('movement_search', s(20, 0), lost=1) == (-20, 0)
    assert m.shift() == (-40, 0)                                # 320 wide
    assert m.call('movement_search', s(25, 5), lost=2) == (-25, -5)
    assert m.call('movement_search', s(26, 5), lost=0) == (-1, 0)
    m.call('movement_start', s(90, 0))                          # a second press: nothing is left of the first
    assert m.call('movement_search', s(92, 0), lost=0) == (-2, 0)

def test_start_stays_inside_the_picture():
    s, m = scene(2), Direct()
    m.call('movement_start', s(0, 0))
    for k in range(1, 5):
        m.call('movement_search', s(-30 * k, 25 * k), lost=k)
    x, y = m.shift()
    assert 150 + x == 320 - 20 and 110 + y == 2

@pytest.mark.parametrize('w', [80, 160, 320, 640])
def test_other_working_sizes(w):
    s, m = scene(2), Direct()
    m.c.uc.mem_write(FOLLOWER, struct.pack('<ii', w, w * 3 // 4))
    m.area(w // 2, w // 4)
    m.call('movement_start', s(0, 0))
    m.call('movement_search', s(11, -5))
    assert m.shift() == (int(-11 * w / 160), int(5 * w / 160))

def test_without_a_start_or_for_another_kind_nothing_happens():
    s, m = scene(2), Direct()
    m.call('movement_search', s(0, 0))
    assert m.shift() == (77, -77)
    m = Direct(kind=3)
    m.call('movement_start', s(0, 0))
    m.call('movement_search', s(9, 0))
    assert m.shift() == (77, -77)

NONE = 10_000_000                                               # score of a search without a match

def black(k=0):
    return np.random.default_rng(k).choice(np.array([15, 16, 17], np.uint8), (120, 160))

@pytest.mark.parametrize('odd', ['black', 'white', 'another picture', 'upper half black'])
def test_a_frame_that_does_not_fit_is_skipped(odd):
    """Shift kept, not a wild one; the frame after it is measured across the gap."""
    s, m = scene(1), Direct()
    bad = {'black': black(), 'white': black() + 230, 'another picture': scene(30)(0, 0),
           'upper half black': np.where(np.arange(120)[:, None] < 60, black(), s(8, -2))}[odd]
    m.call('movement_start', s(0, 0))
    assert m.call('movement_search', s(4, -1)) == (-4, 1)
    assert m.call('movement_search', bad) == (0, 0) and m.shift() == (0, 0)
    assert m.call('movement_search', s(12, -3), lost=1) == (-8, 2)
    assert m.call('movement_search', s(16, -4), lost=0) == (-4, 1)

def test_skipped_while_lost_keeps_the_sum():
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    m.call('movement_search', s(4, 0))
    assert m.call('movement_search', black(), lost=1) == (-4, 0) and m.shift() == (-8, 0)
    assert m.call('movement_search', s(12, 0), lost=2) == (-12, 0)

def test_black_frames_in_a_row_are_bridged():
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    for k in range(6):
        assert m.call('movement_search', black(k), lost=k) == (0, 0)
    assert m.call('movement_search', s(30, 5), lost=6) == (-30, -5)

def test_match_in_a_skipped_frame_is_the_new_origin():
    """The last match already holds the movement up to the skipped frame, so the movement across it would count twice."""
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    m.call('movement_search', black())
    assert m.call('movement_search', s(20, 0), lost=0) == (0, 0)
    assert m.call('movement_search', s(30, 0), lost=0) == (-10, 0)

def test_a_new_scene_is_taken_after_one_skipped_frame():
    s, new, m = scene(1), scene(30), Direct()
    m.call('movement_start', s(0, 0))
    assert m.call('movement_search', new(0, 0), lost=1) == (0, 0)
    assert m.call('movement_search', new(5, 0), lost=2) == (0, 0)
    assert m.call('movement_search', new(10, 0), lost=3) == (-5, 0)
    m.call('movement_start', black())                           # after a black start: from the first picture with detail
    m.call('movement_search', s(0, 0), lost=1)
    assert m.call('movement_search', s(7, 0), lost=2) == (-7, 0)

@pytest.mark.parametrize('rows,moved', [(30, False), (90, True)])
def test_limit_of_half_a_level(rows, moved):
    """Below a mean difference of half a brightness level in the column values nothing has moved."""
    wave = lambda x: np.tile(np.round(100 + 14 * np.sin((np.arange(160) + x) * 2 * np.pi / 80)).astype(np.uint8), (120, 1))
    m, a, b = Direct(), wave(0), wave(0)
    b[7:7 + rows] = wave(1)[:rows]
    e = np.abs(a[7:113].mean(0) - b[7:113].mean(0)).mean()
    assert (e >= .5) == moved and .1 < e < .9
    m.call('movement_start', a)
    assert m.call('movement_search', b) == ((-1, 0) if moved else (0, 0))

def test_modes_that_do_not_count_losses():
    """Frame task modes 7 and 8: the count of lost frames stays 0 without a match, only the score tells."""
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    assert m.call('movement_search', s(10, 0)) == (-10, 0)
    assert m.call('movement_search', s(20, 0), score=NONE) == (-20, 0)
    assert m.call('movement_search', s(25, 5), score=NONE) == (-25, -5)
    assert m.call('movement_search', s(26, 5), score=NONE - 1) == (-1, 0)

def test_sum_is_limited():
    s, m = scene(1), Direct()
    m.call('movement_start', s(0, 0))
    for total, back in (0x7ffffff0, -20), (-0x7ffffff0, 20):
        m.c.uc.mem_write(m.sym['STATE'] + 4, struct.pack('<i', total))
        x = m.call('movement_search', s(0, 0), lost=1)[0]
        assert 10_000 < abs(x) < 2 ** 31 // 640 and (x > 0) == (total > 0)
        assert m.shift()[0] == (320 - 20 - 150 if total > 0 else 2 - 150)

@pytest.mark.parametrize('w,side', [(160, 16), (320, 16), (640, 32)])
def test_edge_depends_on_the_matched_area(w, side):
    s, m = scene(2), Direct()
    m.c.uc.mem_write(FOLLOWER, struct.pack('<ii', w, w * 3 // 4))
    for sign, want in (1, (2, 2)), (-1, (w - side - 4, w * 3 // 4 - side - 4)):
        m.area(w // 2, w // 4, side)
        m.call('movement_start', s(0, 0))
        for k in range(1, 5):
            m.call('movement_search', s(sign * 40 * k, sign * 25 * k), lost=k)
        x, y = m.shift()
        assert (w // 2 + x, w // 4 + y) == want

@pytest.mark.parametrize('at', ['start', 'search'])
def test_without_a_picture_nothing_happens(at):
    s, m = scene(2), Direct()
    def none(name):
        m.c.write(IMAGE, 'I', 0)
        m.c.uc.mem_write(session.SHIFT, struct.pack('<ii', 77, -77))
        m.c.call(m.sym[name], *((chase.STATE, chase.RECTS) if name == 'movement_search' else ()))
        m.c.write(IMAGE, 'I', chase.IMAGES)
    if at == 'start':
        none('movement_start')
        m.call('movement_search', s(5, 0))
        assert m.shift() == (77, -77)
    else:
        m.call('movement_start', s(0, 0))
        none('movement_search')
        assert m.shift() == (77, -77)
        assert m.call('movement_search', s(5, 0), lost=1) == (-5, 0)

def test_random_state_does_no_harm():
    """A search before any start, with anything in the state: writes only to its own places."""
    s, rng = scene(2), np.random.default_rng(9)
    for k in range(60):
        m, wrote = Direct(), []
        size = m.sym['STATE_END'] - m.sym['STATE']
        m.c.uc.mem_write(m.sym['STATE'], rng.bytes(size))
        if k % 2:
            m.c.write(m.sym['STATE'], 'I', int(rng.integers(0, 5)))
        m.c.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, a, *_: wrote.append(a))
        stack = arm_movement.tracker.STACK
        m.call('movement_search', s(0, 0), lost=1)
        assert all(m.sym['STATE'] <= a < m.sym['STATE_END'] or stack <= a < stack + arm_movement.tracker.STACK_LEN
                   or session.SHIFT <= a < session.SHIFT + 8 for a in wrote)
        x, y = m.shift()
        assert (x, y) == (77, -77) or (2 <= 150 + x <= 300 and 2 <= 110 + y <= 220)

# --- the installer --------------------------------------------------------------------------------

def test_other_firmware_is_refused(monkeypatch):
    base, d = arm_movement.image()
    monkeypatch.setattr(arm_movement, 'image', lambda: (base, d[:0x500000] + bytes([d[0x500000] ^ 1]) + d[0x500001:]))
    with pytest.raises(ValueError, match='firmware'):
        arm_movement.patches()

@pytest.mark.parametrize('what', ['source', 'binary', 'missing'])
def test_a_stale_build_is_refused(what, monkeypatch, tmp_path):
    import shutil
    for folder, names in (('SOURCE', os.listdir(arm_movement.SOURCE)), ('BUILT', ('movement.bin', 'movement.sym', 'movement.sha256'))):
        (tmp_path / folder).mkdir()
        for name in names:                      # single files: work/arm may hold anything else
            shutil.copy(os.path.join(getattr(arm_movement, folder), name), tmp_path / folder)
        monkeypatch.setattr(arm_movement, folder, str(tmp_path / folder))
    arm_movement.patches()
    file = tmp_path / ('SOURCE/movement.c' if what == 'source' else 'BUILT/movement.bin')
    if what == 'missing':
        file.unlink()
    else:
        file.write_bytes(file.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='build.sh'):
        arm_movement.patches()

# --- in the original follower -----------------------------------------------------------------------

class Prototype(variants.Movement):
    def __init__(s, rows=variants.Movement.ROWS):
        super().__init__()
        s.shifts, s.ROWS = [], rows

    def search(s, camera, deliver):
        super().search(camera, lambda: (s.shifts.append(tuple(camera.shift)), deliver()))

def both(w, times, **kw):
    """Results of the Python and the ARM version, and the start of every search."""
    proto = Prototype(slice(16, 105)) if kw.get('picture') == '16:9' else Prototype()
    p, a, starts = session.Camera(prototype=proto, **kw), Camera(**kw), []
    a.uc.hook_add(UC_HOOK_CODE, lambda *_: starts.append((a.read(session.SHIFT, 'i'), a.read(session.SHIFT + 4, 'i'))), begin=0x189d920, end=0x189d920)
    same = [(p.live_frame(w.frame(t)), a.live_frame(w.frame(t))) for t in times]
    for x, y in same:
        assert (x.x, x.y, x.score, x.status, x.lost) == (y.x, y.y, y.score, y.status, y.lost)
    assert starts == proto.shifts
    assert p.starts == a.starts and p.result_codes == a.result_codes and p.focus_point == a.focus_point
    return [y for _, y in same], a

@pytest.mark.parametrize('kind', ['plain', 'hard'])
@pytest.mark.parametrize('speed', [0.2, 2, 6])
def test_turn_is_the_same_as_in_python(kind, speed):
    both(world(lambda t: (speed * t, .1 * t), lambda t: (START[0] + speed * t * .9, START[1]), kind=kind), frame_times(400))

def test_turn_in_16_9_is_the_same_as_in_python():
    both(world(lambda t: (2 * t, .3 * t), kind='hard'), frame_times(300), picture='16:9')

def test_step_beyond_the_radius_is_followed():
    out, _ = both(world(lambda t: (0, 0) if t < 42 else (200, 0)), frame_times(150))
    assert abs(out[-1].x - START[0] + 200) < 10 and not out[-1].lost

def test_hidden_subject_during_a_turn():
    w = world(lambda t: (0, 0) if t < 42 else (100, 0) if t < 58 else (200, 0), lambda t: (-500, 0) if 42 < t < 58 else START, seed=1)
    out, _ = both(w, frame_times(150))
    assert out[3].lost and not out[-1].lost

def test_gaps_loss_and_restart():
    gone = lambda t: (-900, 0) if 100 < t < 800 else START
    out, c = both(world(lambda t: (.05 * t, 0), gone), frame_times(1100, burst_at=750, gap=60))
    assert len(c.starts) > 1 and any(r.lost for r in out)

def test_second_press():
    w = world(lambda t: (.3 * t, 0))
    p, a = session.Camera(prototype=variants.Movement()), Camera()
    for c in (p, a):
        c.out = [c.live_frame(w.frame(t)) for t in frame_times(100)]
        c.press((4, 3))
        c.out += [c.live_frame(w.frame(t + 100)) for t in frame_times(200)]
    assert [(r.x, r.y, r.lost) for r in p.out] == [(r.x, r.y, r.lost) for r in a.out] and len(a.starts) == 2

@pytest.mark.parametrize('mode', [7, 8])
def test_hidden_subject_in_modes_that_do_not_count_losses(mode):
    w = world(lambda t: (0, 0) if t < 42 else (100, 0) if t < 58 else (200, 0), lambda t: (-500, 0) if 42 < t < 58 else START, seed=1)
    c = Camera()
    c.write(0x1cfb164, 'B', mode)
    out, scores = [], []
    for t in frame_times(150):
        out.append(c.live_frame(w.frame(t)))
        scores.append(out[-1].score)
    assert scores[3] >= NONE and not any(r.lost for r in out)   # hidden, and not counted
    assert abs(out[-1].x - START[0] + 200) < 10 and scores[-1] < NONE

def test_black_frame_in_a_turn():
    w, c = world(lambda t: (.96 * t, .24 * t), kind='hard'), Camera()
    for k, t in enumerate(frame_times(250)):
        f = w.frame(t)
        r = c.live_frame(dataclasses.replace(f, image=np.full_like(f.image, 16)) if k == 7 else f)
        assert k != 7 or max(map(abs, c.total)) <= 5
    assert abs(r.x - f.x) < 12 and abs(r.y - f.y) < 12 and not r.lost

def test_stop_during_a_search_and_a_new_press():
    """The frame task ends the follow while the follower is between its own two messages of one frame."""
    class Stopped(Camera):
        stop = False
        def call(s, addr, *args, **kw):
            if s.stop and addr == chase.DISPATCH and args[1] != 0x174a:
                s.stop = False
                payload = bytes(s.uc.mem_read(chase.MSGBUF, 0x60))
                for buf in (s.inbox - session.INBOX, s.inbox):
                    s.uc.mem_write(buf, struct.pack('<H', 0x1656) + bytes(14))
                super().call(session.DISABLE)
                s.uc.mem_write(chase.MSGBUF, payload)
            return super().call(addr, *args, **kw)
    w, c = world(lambda t: (.3 * t, 0)), Stopped()
    for k, t in enumerate(frame_times(400)):
        c.stop = k == 5
        r = c.live_frame(w.frame(t))
        if k == 5:
            assert not c.stop
        if k == 10:
            c.press(session.nearest_point(*w.where(t)))
    assert len(c.starts) >= 2 and not r.lost and abs(r.x - w.where(t)[0]) < 45

def test_registers_and_memory_are_kept():
    """Around the hook in the search: all registers and the stack as they were, r8 as the replaced instruction leaves it."""
    c, before, checked, wrote = Camera(), [], [], []
    regs = [getattr(A, f'UC_ARM_REG_R{k}') for k in range(13)] + [A.UC_ARM_REG_SP, A.UC_ARM_REG_LR]
    get = lambda: [c.uc.reg_read(r) for r in regs]
    c.uc.hook_add(UC_HOOK_CODE, lambda *_: before.append((get(), bytes(c.uc.mem_read(c.uc.reg_read(A.UC_ARM_REG_SP), 0x280)))), begin=0x189d91c, end=0x189d91c)
    def after(*_):
        old, stack = before[-1]
        old[8] = c.read(old[5], 'B')
        checked.append(get() == old and bytes(c.uc.mem_read(old[13], 0x280)) == stack and old[13] % 8 == 0)
    c.uc.hook_add(UC_HOOK_CODE, after, begin=0x189d920, end=0x189d920)
    lo, hi = c.symbols['CODE'], c.symbols['CODE_END']
    def write(uc, access, a, n, v, _):
        if lo <= uc.reg_read(A.UC_ARM_REG_PC) < hi:
            wrote.append(a)
    c.uc.hook_add(UC_HOOK_MEM_WRITE, write)
    w = world(lambda t: (t, 0))
    for t in frame_times(100):
        c.live_frame(w.frame(t))
    assert len(checked) == 5 and all(checked)
    stack = arm_movement.tracker.STACK
    outside = [a for a in wrote if not (c.symbols['STATE'] <= a < c.symbols['STATE_END'] or stack <= a < stack + arm_movement.tracker.STACK_LEN)]
    assert set(outside) == {session.SHIFT, session.SHIFT + 4}

def test_original_never_touches_the_places():
    c, touched = session.Camera(), []
    for first, end in arm_movement.PLACES:
        sym = arm_movement.symbols()
        c.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, lambda uc, access, a, *_: touched.append(a), begin=sym[first], end=sym[end] - 1)
    w = world(lambda t: (t, 0), lambda t: (-900, 0) if 200 < t < 900 else START)
    for t in frame_times(1100):
        c.live_frame(w.frame(t))
    assert not touched

def test_cost():
    c = Camera(measure=True, count=True)
    w = world(lambda t: (t, 0), kind='hard')
    out = [c.live_frame(w.frame(t)) for t in frame_times(200)]
    assert max(c.added) < 400_000 and all(c.added)
    assert arm_movement.tracker.STACK + arm_movement.tracker.STACK_LEN - 0x100 - c.lowest < 0x1800 / 2
