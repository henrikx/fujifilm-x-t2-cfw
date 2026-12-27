"""The improved Wide/Tracking as ARM code (ultratrack/follow/) against the Python prototype it was made from. Needs ultratrack/follow/build.sh."""
import dataclasses, struct
import numpy as np
import pytest
import chase, follow_arm, session
from session import World, frame_times, point_xy
from follow_arm import Direct

ONE = 65536
guard = follow_arm.reference()

@pytest.fixture(scope='module', params=['plain', 'neon'])
def c(request):
    return Direct(request.param)

def scene(seed, noise=2., blur=5):
    """at(x, y): a 640x480x3 picture out of a larger coloured texture."""
    rng = np.random.default_rng(seed)
    a = rng.normal(0, 1, (400, 440, 3))
    for axis in (0, 1):
        a = sum(np.roll(a, k, axis) for k in range(blur))
    a = np.array((120, 128, 128)) + np.array((40, 12, 12)) * a / a.std((0, 1))
    a = np.kron(a, np.ones((4, 4, 1)))
    return lambda x, y, light=1.: np.clip((a[480 + y:960 + y, 560 + x:1200 + x] - (0, 128, 128)) * light + (0, 128, 128) + rng.normal(0, noise, (480, 640, 3)), 0, 255).astype(np.uint8)

ROOM = Direct.ROOM

@pytest.mark.parametrize('picture', ['3:2', '16:9'])
def test_movement_and_light(c, picture):
    rng, s, band = np.random.default_rng(5), scene(1), chase.BANDS[picture]
    p, state = guard.Light(band), []
    c('forget_picture')
    x = y = 0
    for k in range(40):
        if k > 25:                              # slower than a pixel of the 160 wide picture per frame
            x, y = x + 2, y - 1
        elif k:
            x, y = np.clip((x + rng.integers(-260, 260) // (1 if k % 3 else 20), y + rng.integers(-130, 130) // (1 if k % 3 else 20)), (-400, -300), (400, 300))
        compare_light(c, p, s(int(x), int(y), 1 + .5 * np.sin(k)), picture, 33 * k, 1e-4 * (k + 1))

def compare_light(c, p, image, picture, time, exact):
    """One more picture for both. Returns the ARM code's numbers."""
    p.new_frame(None, follow_arm.as_camera(image, chase.BANDS[picture])[1], time)
    c.open(image, picture)
    c('new_light', time)
    have, level, shift, before, back, unsure = c.light()
    assert have and (shift, before, back) == tuple(tuple(int(v) for v in w) for w in (p.shift, p.before, p.back)), time
    assert unsure == (p.trusted is not None or p.empty is not None), time
    assert abs(level / p.level - 1) < exact, time
    return shift, back, unsure

SPOILT = {'black': lambda i, k: np.zeros_like(i), 'white': lambda i, k: np.full_like(i, 255), 'dim': lambda i, k: (i * .1).astype(np.uint8),
          'flash': lambda i, k: np.clip(i.astype(int) * 4, 0, 255).astype(np.uint8), 'something else': lambda i, k: scene(50 + k)(0, 0)}

@pytest.mark.parametrize('picture', ['3:2', '16:9'])
@pytest.mark.parametrize('what', SPOILT)
@pytest.mark.parametrize('count', [1, 3, 20])
def test_spoilt_pictures(c, what, count, picture):
    """Pictures that show nothing, or something else, in a turn: what was measured on them is taken back, or not, as in Python; 20 of them are more
    than 500 ms. With a match in between in every second case."""
    s, p, out = scene(1), guard.Light(chase.BANDS[picture]), []
    c('forget_picture')
    for k in range(count + 14):
        image = s(-200 + 11 * k, 3 * k)
        if 5 <= k < 5 + count:
            image = SPOILT[what](image, k)
        out.append(compare_light(c, p, image, picture, 1000 + 33 * k, .004))        # the light of a picture whose brightness is not kept comes from its sums
        if count == 3 and k == 6:
            p.matched()
            c('trust_light')
    if what in ('black', 'white'):
        assert out[5] == ((0, 0), (0, 0), True) and (count == 20 or not out[-1][2])
    if what == 'something else' and count == 1:
        assert any(back != (0, 0) for _, back, _ in out)

def make_look(c, image, x, y, inner=8, band=27, noise=None):
    """The same look in both, from the same place; noise: a renewed one, its patch in 1/128 levels."""
    look, at = guard.Look.of(image, x, y, band, inner), c.sym['looks']
    c('take_patch', at, 256 * x, 256 * y)
    assert (np.frombuffer(c.uc.mem_read(at, 1536), np.int16).reshape(3, 16, 16) / 128 == look.patch.transpose(2, 0, 1)).all()
    if noise is not None:
        look = guard.Look(np.round(np.clip(look.patch + noise, 0, 255) * 128) / 128, inner)
        look.band = band
        c.uc.mem_write(at, (look.patch.transpose(2, 0, 1) * 128).astype(np.int16).tobytes())
    c('make_look', at)
    c('make_small', at)
    return look, at

def set_light(c, look, at, k):
    look.light = min(k, 1.), max(k, 1.)
    c.uc.mem_write(at + GAINS, struct.pack('<II', *(int(v * 8192) for v in look.light)))

def place_at(c):
    d, x, y = struct.unpack('<Iii', c.uc.mem_read(ROOM, 12))
    return d, x / 256, y / 256

GAINS = 1536 + 20 + 512 + 12            # struct look: patch, model, contrast and its inverse, level

@pytest.mark.parametrize('light', [1., .7, 1.6])
@pytest.mark.parametrize('picture', ['3:2', '16:9'])
def test_best_place(c, light, picture):
    """The difference to 0.002, the place unless two are as good as each other to that."""
    s, band, rng = scene(2), chase.BANDS[picture], np.random.default_rng(3)
    first, second = s(0, 0), s(6, 4, light)
    images = [follow_arm.as_camera(i, band)[0] for i in (first, second)]
    worst, other = 0, 0
    for k in range(40):
        x, y = (int(v) for v in rng.integers((0, 0), (640, 480)))
        c.open(first, picture)
        look, at = make_look(c, images[0], x, y, band=band, noise=rng.normal(0, 3, (16, 16, 3)) if k % 2 else None)
        assert abs(c.read(at + 1536 + 532, 'I') / 256 - look.contrast) < .01
        set_light(c, look, at, light)
        c.open(second, picture)
        for reach in (0, 4, 8):
            px, py = (int(v) / 256 for v in rng.integers((x - 10, y - 8), (x - 1, y + 1)) * 256 + (rng.integers(0, 256, 2) if k % 3 else 0))     # places are not whole pixels
            d, patch, place = look.best(images[1], px, py, reach)
            c.call_with(c.sym['best'], at, int(256 * px), int(256 * py), reach, ROOM)
            got, gx, gy = place_at(c)
            worst = max(worst, abs(got / ONE - d))
            if (gx, gy) != place:
                other += 1
                assert abs(look.best(images[1], gx, gy, 0)[0] - d) < .002
    assert worst < .002 and other <= 2

@pytest.mark.parametrize('light', [1., 1.4])
@pytest.mark.parametrize('picture', ['3:2', '16:9'])
def test_scan(c, light, picture):
    s, band, rng = scene(4), chase.BANDS[picture], np.random.default_rng(3)
    first, second = s(0, 0), s(100, 40, light)
    a, b = (follow_arm.as_camera(i, band) for i in (first, second))
    same = 0
    for k in range(12):
        x, y = (int(v) for v in rng.integers((30, 70), (610, 410)))
        c.open(first, picture)
        look, at = make_look(c, a[0], x, y, band=band)
        set_light(c, look, at, light)
        c.open(second, picture)
        reach = (160, 240, 360, 800)[k % 4]
        x, y, count = x + .75, y + .25, 3 + k % 3
        want = look.scan(b[1], x, y, reach, count, odd=k % 2)
        n = c.call_with(c.sym['scan'], at, int(256 * x), int(256 * y), reach, k % 2, ROOM, count)
        got = [tuple(v / 256 for v in struct.unpack('<ii', c.uc.mem_read(ROOM + 12 * i + 4, 8))) for i in range(n)]
        same += got == [tuple(int(v) for v in p) for p in want]
    assert same >= 11

def test_calls_know_the_instruction_set():
    """All C is Thumb code. The original is ARM code: a call into Thumb code has to be a blx, and a plain jump cannot get there."""
    for kind in 'plain', 'neon':
        sym, new = follow_arm.symbols(kind), follow_arm.patches(kind)
        assert all(sym[n] & 1 for n in ('on_start', 'on_press', 'on_track', 'on_choose', 'before_search', 'after_frame', 'twice_median', 'best', 'open_picture', 'compare_pixels', 'scale_detail'))
        assert not any(sym[n] & 1 for n in ('wake_vectors', 'hook_search', 'hook_rescan', 'track', 'clock_ms', 'CODE', 'shared'))
        for at, (_, name, link) in (follow_arm.HOOKS | follow_arm.CHOICES).items():
            w = struct.unpack('<I', new[at])[0]
            to = at + 8 + ((w & 0xffffff ^ 0x800000) - 0x800000) * 4 + (w >> 24 & 1) * 2 * (w >> 28 == 15)
            assert (to, w >> 28) == ((sym[name] & ~1, 15) if sym[name] & 1 else (sym[name], 14)) and (link or not sym[name] & 1)
    with pytest.raises(ValueError):
        follow_arm.arm_movement.jump(0x18b14d4, 0x25401)

# --- the whole follower ----------------------------------------------------------------------------

START = point_xy((6, 3))
turn = lambda v, u=0.: lambda t: (v * t, u * t)

class Lit(World):
    """Gets darker by 40 % in 300 ms."""
    def frame(s, t):
        f = super().frame(t)
        return dataclasses.replace(f, image=np.clip(f.image * (1 - .4 * min(t / 300, 1)), 0, 255).astype(np.uint8))

def both(w, times, mode=None, events={}, readings=None, **kw):
    """Python and ARM on the same frames: [((x, y, score, lost, sure), the same of the ARM code)]. readings(t): {point: (quality, distance)}"""
    cameras, out = (follow_arm.ReferenceCamera(**kw), follow_arm.Camera(**kw)), []
    for k, t in enumerate(times):
        f, row = w.frame(t), []
        for c in cameras:
            if mode:
                c.write(0x1cfb164, 'B', mode)
            if k in events:
                events[k](c)
            g = c if isinstance(c, follow_arm.Camera) else c.prototype
            if readings:
                g.measured(t, readings(t))
            r = c.live_frame(f)
            row.append((r.x, r.y, r.score, bool(g.missed), bool(g.sure if g is c else g.sure_of_it)))
        out.append(tuple(row))
    return out, cameras

def gone(t):
    return START if t < 150 or t > 600 else (-900, 0)

@pytest.mark.parametrize('mode', [None, 7, 8])
@pytest.mark.parametrize('rate', [30, 60])
def test_hidden_in_a_turn(rate, mode):
    out, _ = both(World(3, 'hard', turn(.3), lambda t: (gone(t)[0] + .3 * t, gone(t)[1])), frame_times(900, rate), mode)
    assert [a for a, _ in out] == [b for _, b in out]
    assert any(a[3] for a, _ in out) and not out[-1][0][3]

@pytest.mark.parametrize('picture', ['3:2', '16:9'])
def test_turn_with_other_light(picture):
    out, _ = both(Lit(5, 'hard', turn(.8, .1), lambda t: START), frame_times(500, 30), picture=picture)
    assert [a[:2] + a[3:] for a, _ in out] == [b[:2] + b[3:] for _, b in out]

@pytest.mark.parametrize('lost', [False, True])
def test_a_focus_scan_starts_where_the_subject_is(lost):
    """The message 0x1658 with the user's old point: the look stays, the start is at the subject; ignored while it is lost."""
    w = World(3, 'hard', turn(.5), lambda t: gone(t) if lost else START)
    out, (p, c) = both(w, frame_times(500, 30), events={9: lambda c: c.new_start((6, 3))})
    assert [a for a, _ in out] == [b for _, b in out]
    assert len(p.starts) == len(c.starts) == (1 if lost else 2)
    assert lost or abs(out[-1][1][0] - w.frame(frame_times(500, 30)[-1]).x) < 6

# --- the rules one by one. Each scene but `fast turn` is one in which a rule decides: with it switched off in Python the places differ

def swing(v, way):
    """The camera turns at v pixels per ms and back, `way` pixels each time."""
    return lambda t: (abs((v * t + way / 2) % (2 * way) - way) - way / 2, 0)

class Spoilt(World):
    """Frames `which` are black."""
    which = 9, 10
    def frame(s, t):
        f = super().frame(t)
        return dataclasses.replace(f, image=np.zeros_like(f.image)) if round(t * .03) in s.which else f

class Other(Spoilt):
    """They show another scene."""
    def frame(s, t):
        f = super(Spoilt, s).frame(t)
        return dataclasses.replace(f, image=World(77, 'hard', swing(.3, 150), lambda t: (-900, 0)).frame(t).image) if round(t * .03) in s.which else f

class Blurred(World):
    """A fast turn, and the picture is smeared by it from 60 to 130 ms."""
    def frame(s, t):
        f = super().frame(t)
        if not 60 <= t < 130:
            return f
        i, n = f.image.astype(np.float32), 130
        return dataclasses.replace(f, image=(sum(np.roll(i, k, 1) for k in range(-n // 2, n // 2)) / n).astype(np.uint8))

class Twin(World):
    """A second subject beside the first, which goes away later."""
    def frame(s, t):
        f = super().frame(t)
        i, (x, y) = f.image.copy(), (int(v) for v in s.twin(t))
        fx, fy = int(f.x), int(f.y)
        n = 20
        if n <= fx < 640 - n and n <= fy < 480 - n and n <= x < 640 - n:
            s.patch = i[fy - n:fy + n, fx - n:fx + n].copy()
        if n <= x < 640 - n:
            i[y - n:y + n, x - n:x + n] = s.patch
        return dataclasses.replace(f, image=i)
    twin = staticmethod(lambda t: (START[0] + 110 - .03 * t, START[1] + 10))

SCENES = {'speed': lambda: World(3, 'hard', turn(.1), lambda t: (START[0] - 100 + .3 * t if not 300 < t < 500 else -900, START[1])),
          'runner': lambda: World(6, 'hard', turn(.05, .02), lambda t: (START[0] + .25 * t, START[1])),
          'black frames': lambda: Spoilt(3, 'hard', swing(.3, 150), lambda t: START),
          'another scene': lambda: Other(3, 'hard', swing(.3, 150), lambda t: START),
          'fast turn': lambda: World(3, 'hard', swing(2.4, 380), lambda t: START),
          'smeared': lambda: Blurred(3, 'hard', swing(2.4, 380), lambda t: START),
          'things alike': lambda: Twin(3, 'hard', turn(.05), lambda t: START if not 410 < t < 890 else (-900, 0)),
          'easy ground': lambda: World(8, 'easy', swing(.4, 200), lambda t: (START[0] + .1 * t, START[1]))}

@pytest.mark.parametrize('picture', ['3:2', '16:9'])
@pytest.mark.parametrize('rate', [30, 60])
@pytest.mark.parametrize('name', SCENES)
def test_the_rules(name, rate, picture):
    out, _ = both(SCENES[name](), frame_times(1100, rate), picture=picture)
    assert [a for a, _ in out] == [b for _, b in out]

def in_depth(kind, seed=5):
    """(scene, its readings): the subject comes closer, goes away, or is changed for another one at once; 1 in 5 readings fails, 1 in 12 sees something else."""
    size = {'closer': lambda t: 1 + .7 * min(t / 1000, 1), 'farther': lambda t: 1 - .4 * min(t / 1000, 1), 'at once': lambda t: 1.3 if t > 700 else 1., 'and back': lambda t: 1.3 - .3 * abs(t - 600) / 600}[kind]
    w, rng, at = World(seed, 'hard', turn(.1), lambda t: (START[0] + .05 * t, START[1])), np.random.default_rng(seed), {}
    w.grow = size
    def readings(t):
        if t not in at:
            at[t] = {(c, r): (2 if rng.random() < .2 else 0, int(2000 * size(t) + rng.normal(0, 15) - 700 * (rng.random() < 1 / 12))) for c in range(13) for r in range(7)}
        return at[t]
    return w, readings

@pytest.mark.parametrize('rate', [10, 30, 60])
@pytest.mark.parametrize('kind', ['closer', 'farther', 'at once', 'and back'])
def test_the_looks_are_taken_anew_at_another_size(kind, rate):
    w, readings = in_depth(kind)
    out, (p, _) = both(w, frame_times(1300, rate), readings=readings)
    assert [a for a, _ in out] == [b for _, b in out]
    without, _ = both(w, frame_times(1300, rate))
    assert rate == 10 or (out != without) == (kind != 'at once')        # a leap is another thing at the point, not another size

def test_a_new_press_takes_a_new_look():
    """All but where the wide search was, the last picture and the last match's difference, which outlive a press in Python only: taken away there."""
    def press(c):
        c.press((9, 4))
        if isinstance(c, follow_arm.ReferenceCamera):
            c.prototype.__dict__.update(movement=None, scans=0, then=None, swung=-np.inf, here=np.inf)
    w = World(3, 'hard', turn(.2), lambda t: START)
    out, (p, c) = both(w, frame_times(700, 30), events={9: press})
    assert len(c.starts) == 2 and [a[:2] for a, _ in out] == [b[:2] for _, b in out]
    x, y = point_xy((9, 4))
    assert abs(out[9][1][0] - x) < 4 and abs(out[9][1][1] - y) < 4

def test_the_result_shows_the_held_box_and_never_gives_up():
    """In the frame of the loss already, and after more frames than the original waits (30)."""
    c = follow_arm.Camera()
    w = World(3, 'hard', turn(.13), lambda t: START if t < 100 else (-900, 0))
    boxes = []
    callback = 0x1883cec
    c.uc.hook_add(follow_arm.UC_HOOK_CODE, lambda *_: boxes.append((c.rect(), c.read(chase.OUT_STATUS, 'B'))), begin=callback, end=callback)
    for t in frame_times(1500, 30):
        r = c.live_frame(w.frame(t))
        if c.missed:
            assert boxes[-1] == ((r.x - 15, r.y - 15, r.x + 15, r.y + 15), 2)
            assert abs(r.x - (START[0] - .13 * t)) < 30
    assert c.missed and c.following and len(c.starts) == 1 and 4 not in c.result_codes

def test_other_starts_are_left_alone():
    """Kind 0, no Wide/Tracking: the original alone, whatever was followed before."""
    w = World(3, 'hard', turn(.1), lambda t: START)
    stock, c = session.Camera(), follow_arm.Camera()
    for k in (stock, c):
        k.write(session.AREA_MODE, 'B', 7)
        k.out = [k.live_frame(w.frame(t)) for t in frame_times(300, 30)]
    assert [(r.x, r.y, r.score) for r in stock.out] == [(r.x, r.y, r.score) for r in c.out] and not c.state[4]

def places(c, w, times, events={}):
    out = []
    for k, t in enumerate(times):
        if k in events:
            events[k](c)
        r = c.live_frame(w.frame(t))
        out.append((r.x, r.y, r.score))
    return out

FAST, TIMES = World(3, 'hard', turn(.5), lambda t: START), frame_times(400, 30)

@pytest.fixture(scope='module')
def alone():
    """Fuji's tracking and ours on a turn that the first one loses."""
    a, b = places(session.Camera(), FAST, TIMES), places(follow_arm.Camera(kind='neon'), FAST, TIMES)
    assert a != b
    return a, b

@pytest.mark.parametrize('kind, choice, fuji', [('neon', 0, 0), ('neon-0', 0, 1), ('neon-1', 0, 0), ('neon-1', 1, 1)])
def test_choice_in_the_menu(alone, kind, choice, fuji):
    c = follow_arm.Camera(kind=kind, choice=choice)
    assert places(c, FAST, TIMES) == alone[not fuji]
    assert c.read(c.sym['shared'] + 20, 'I') == (choice == 1) and c.state[4] == (not fuji)

@pytest.mark.parametrize('byte, ultra', [(0, 1), (1, 0), (2, 1), (0xff, 1)])
def test_only_1_is_wide_tracking(byte, ultra):
    c = follow_arm.Camera(kind='neon')
    c.write(follow_arm.CHOICE, 'B', byte)
    places(c, FAST, TIMES)
    assert c.read(c.sym['shared'] + 20, 'I') == ultra

@pytest.mark.parametrize('kind', ['neon-0', 'neon-1'])
def test_the_choice_holds_until_the_next_press(alone, kind):
    """Changed in the menu while the button is held, with a start after a focus scan behind it."""
    fuji = int(kind[-1])
    for first in (0, 1):
        c = follow_arm.Camera(kind=kind, choice=first)
        used = []
        def change(c): c.choose(1 - first)
        places(c, FAST, TIMES, {2: change, 4: lambda c: c.new_start((6, 3)), 7: lambda c: used.append(c.state[4]), 8: lambda c: c.press((6, 3))})
        assert used == [first != fuji] and c.state[4] == (first == fuji)

@pytest.mark.parametrize('at, value', [(follow_arm.DRIVE, 0x2c), (follow_arm.MOVIE_VIEW, 1)])
def test_a_movie_is_left_to_the_original(alone, at, value):
    c = follow_arm.Camera(kind='neon')
    c.write(at, 'B', value)
    assert places(c, FAST, TIMES) == alone[0] and not c.state[4]

def test_each_press_begins_from_nothing():
    """Our own memory is full of rubbish before a press: the same places."""
    out = []
    for rubbish in (0, 0xa5):
        c = follow_arm.Camera(kind='neon')
        def spoil(c):
            c.press((6, 3))
            at = c.sym['OURS']
            c.uc.mem_write(at, bytes([rubbish]) * (c.sym['ULTRA'] - at))
        out.append(places(c, FAST, TIMES, {6: spoil}))
    assert out[0] == out[1]

@pytest.mark.parametrize('forced', ['nothing', 'doubt', 'loss'])
@pytest.mark.parametrize('name', ['new texture of 4 px', 'new texture of 8 px', 'new texture of 16 px', 'only noise'])
def test_the_dearest_frame(name, forced):
    """Below 16.7 million instructions, what the original alone needs at worst in the scenes of versus.py; and never two full searches."""
    import follow_cost
    for everything, ours, radius in follow_cost.run(name, forced, frames=9):
        assert everything < 16.7
        assert radius is None or radius <= (40 if ours < 4 else 16)

# --- 1:1: the prototype does not know it, so the truth is what was drawn ---------------------------

def sides(image, level=0):
    """The picture of 1:1: columns 107 to 532 of 640."""
    image = image.copy()
    image[:, :107] = image[:, 533:] = (level, 128, 128)
    return image

@pytest.mark.parametrize('level', [0, 255])
def test_movement_at_1_1(c, level):
    """What lies beside the picture has no part in it: other brightness there, the same numbers."""
    rng, s, x, y = np.random.default_rng(6), scene(1), 0, 0
    c('forget_picture')
    for k in range(20):
        ox, oy = x, y
        if k:
            x, y = (int(v) for v in np.clip((x + 4 * rng.integers(-40, 41), y + 4 * rng.integers(-25, 26)), (-400, -300), (400, 300)))
        c.open(sides(s(x, y), level if k % 2 else 0), '1:1')
        c('new_light', 33 * k)
        _, light, shift, _, back, _ = c.light()
        assert tuple(np.add(shift, back)) == ((ox - x, oy - y) if k else (0, 0)) and abs(light - 1) < .02, (k, shift, light)

@pytest.mark.parametrize('what', ['turn', 'hidden'])
def test_the_whole_follower_at_1_1(what):
    w = World(3, 'hard', turn(.2 if what == 'turn' else .1, .1), lambda t: START if what == 'turn' else (START if not 150 < t < 500 else (-900, 0)))
    c = follow_arm.Camera(kind='neon', measure=True, count=True)
    c.uc.mem_write(session.ASPECT, struct.pack('<HH', 1, 1))
    for t in frame_times(900, 30):
        f = w.frame(t)
        r = c.live_frame(dataclasses.replace(f, image=sides(chase.to_ycc(f.image))))
        assert r.instructions < 16.7e6
        if what == 'turn' or t < 150 or t > 700:
            assert max(abs(r.x - f.x), abs(r.y - f.y)) < 8, t
    assert c.state[4]

def white(image):
    """Nine tenths of it clipped."""
    image = chase.to_ycc(image).astype(int)
    return np.clip(image + (np.percentile(255 - image[..., 0], 90), 0, 0), 0, 255).astype(np.uint8)

def test_nearly_white_picture(c):
    """Another place than in Python only where Python has both as good as each other: rounding. The contrast is small
    there, so the differences are less exact than elsewhere."""
    s, rng = scene(2), np.random.default_rng(3)
    first, second = white(s(0, 0)), white(s(6, 4))
    a, b = (follow_arm.as_camera(i, chase.BAND)[0] for i in (first, second))
    for k in range(60):
        x, y = (int(v) for v in rng.integers((40, 70), (600, 410)))
        c.open(first)
        look, at = make_look(c, a, x, y)
        c.open(second)
        d, _, place = look.best(b, x - 6, y - 4, 8)
        c.call_with(c.sym['best'], at, 256 * (x - 6), 256 * (y - 4), 8, ROOM)
        got, gx, gy = place_at(c)
        assert abs(got / ONE - d) < .008
        assert (gx, gy) == place or look.best(b, gx, gy, 0)[0] - d < .001
