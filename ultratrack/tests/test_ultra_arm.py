"""UltraTrack's building blocks as ARM code (ultratrack/follow/ultra*.c) against the Python (ultratrack/sim/rebuild/). Needs ultratrack/follow/build.sh. More scenes: ultratrack/sim/rebuild/ultra_arm.py."""
import itertools, os, re, sys
import numpy as np
import pytest
from unicorn import UC_HOOK_CODE, arm_const
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import anchor, ultra_arm

KINDS = 'plain', 'neon'

def light(p, by, add=0):
    q = anchor.Pyramid.of({w: np.clip((a - (0, 128, 128)) * by + (add, 128, 128), 0, 255).astype(np.uint8) for w, a in p.level.items()}, p.band)
    return q

def in_16_9(p, bands=60):
    q = anchor.Pyramid.of({w: a.copy() for w, a in p.level.items()}, bands)
    q.band = bands
    for w, a in q.level.items():
        a[:bands * w // 640] = a[len(a) - bands * w // 640:] = 0, 128, 128
    return q

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ultra_arm.CASES)
def test_the_same_on_a_scene(kind, case):
    b = ultra_arm.follow(case, 3324, kind=kind, frames=30 if kind == 'neon' else 12)
    assert len(b.calls['scene']) == b.frames

@pytest.fixture(scope='module')
def birds():
    """Short scenes of flock.py: [(times, pyramids, start)]."""
    import flock
    out = []
    for kind, span, shake in ('turns', 105, .5), ('flock', 25, .5), ('flock', 45, .5), ('swarm', 11, .5):
        fs = flock.frames(1, kind, span, shake, length=1000)
        ps = [ultra_arm.as_camera({w: v.astype(np.uint8) for w, v in anchor.Pyramid(f.image, 27).level.items()}) for f in fs]
        out.append(([f.time for f in fs], [anchor.Pyramid.of(p, 27) for p in ps], (fs[0].x, fs[0].y)))
    return out

@pytest.mark.parametrize('kind', ('near', 'near-plain'))
@pytest.mark.parametrize('number', range(4))
def test_the_same_with_turning_birds_and_flocks(kind, number, birds):
    """As in the long file, with FLOCK=1 (ultratrack/docs/birds.md); KINDS are built without."""
    times, pyramids, start = birds[number]
    with ultra_arm.Beside(kind) as b:
        t = ultra_arm.anchor.Tracker(start, band=27)
        for k in range(60 if kind == 'near' else 20):
            t.step(pyramids[k], times[k])
        assert t.blob.r and ultra_arm.blob.FLOCK and (number == 0 or kind != 'near' or t.blob.mates)

@pytest.mark.parametrize('kind', KINDS)
def test_the_same_when_the_light_changes_at_once(kind):
    b = ultra_arm.follow('turn:hard:200', 3324, kind=kind, spoil=lambda k, p: light(p, .3) if 5 <= k < 9 else light(p, .2, 200) if k == 12 else light(p, 0) if k == 15 else p)
    assert len(b.calls['step']) == b.frames

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['turn:hard:200', 'bird:tones:45', 'bird:clear:215', 'walkhidden:hard:800'])
def test_the_same_while_the_exposure_changes(kind, case):
    """Up and down by a stop and a half, with white that stays white."""
    ultra_arm.follow(case, 3326, kind=kind, frames=40 if kind == 'neon' else 15, spoil=lambda k, p: light(p, 2. ** (1.5 * np.sin(k / 4))))

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['turn:hard:200', 'bird:clear:25:0.5+press'])
def test_the_same_in_16_9(kind, case):
    b = ultra_arm.follow(case, 3324, kind=kind, frames=15, spoil=lambda k, p: in_16_9(p))
    assert len(b.calls['scene']) == b.frames

@pytest.mark.parametrize('kind', KINDS)
def test_detail_of_black_beside_white_is_cut_off(kind):
    """More than 8 bits hold, to both sides, and more after the light has changed."""
    def spoil(k, p):
        levels = {w: a.copy() for w, a in p.level.items()}
        for w, a in levels.items():
            a[a.shape[0] // 2:, :, 0] = np.where(np.random.default_rng(w).random(a[a.shape[0] // 2:, :, 0].shape) < (.1 if w > 80 else .9), 255, 0) >> (2 if k < 6 else 0)
        return anchor.Pyramid.of(levels, p.band)
    b = ultra_arm.follow('turn:hard:200', 3324, kind=kind, frames=9, spoil=spoil, only=('scene',))
    assert abs(b.last_scene.last[160]).max() == 127

def in_1_1(p):
    """Black outside columns 107 to 532 of 640."""
    levels = {}
    for w, a in p.level.items():
        a = levels[w] = a.copy()
        a[:, :107 * w // 640] = a[:, -(-533 * w // 640):] = 0, 128, 128
    return anchor.Pyramid.of(levels, p.band, anchor.SIDE)

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['turn:hard:200', 'turn:plain:120', 'bird:clear:25:0.5+press', 'bird:trees:90', 'dullwalk:plain:3', 'walkhidden:hard:800', 'photo:belfast_farmhouse.0:120+press'])
def test_the_same_in_1_1(kind, case):
    ultra_arm.follow(case, 3324, kind=kind, frames=30 if kind == 'neon' else 8, spoil=lambda k, p: in_1_1(p), side=anchor.SIDE)

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['turn:hard:200', 'photo:belfast_farmhouse.0:120+press'])
def test_every_patch_of_the_looks(kind, case):
    b = ultra_arm.follow(case, 3324, kind=kind, frames=8, only=('looks',), spoil=lambda k, p: light(p, .6) if k > 4 else p)
    assert b.calls['look_around'] and b.calls['far_places']

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['bird:clear:215', 'bird:pair:25', 'bird:tones:45', 'bird:trees:16+press', 'dullwalk:plain:3'])
def test_spots(kind, case):
    b = ultra_arm.follow(case, 3325, kind=kind, frames=25, only=('spots',))
    assert b.calls['Blob'] and b.calls['Tones']

@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('case', ['photo:belfast_farmhouse.0:120', 'photo:suburban_football_field.3:60', 'bird:trees:25', 'smallwalk:hard:16', 'nodetail:0', 'turn:hard:200'])
def test_presses(kind, case):
    """All over the picture, up to its edges."""
    pyramids, _, _, band = ultra_arm.scene(case, 3324)
    rng = np.random.default_rng(3)
    with ultra_arm.Beside(kind, only=('press',)) as b:
        for p in (next(pyramids), in_16_9(next(pyramids))):
            for _ in range(20 if kind == 'neon' else 5):
                x, y = int(rng.integers(0, 640 * 16)), int(rng.integers(p.band * 16, (480 - p.band) * 16))
                g = ultra_arm.press.spot(p, x, y)[3]
                for reach, by in ((2, 0), (20, 300), (40, 3000)) if g else ():
                    g.find(p, x + by, y - by, reach)
    assert b.calls['press'] and (case[:5] != 'photo' or kind == 'plain' or b.calls['Grain.find'])

@pytest.mark.parametrize('kind', KINDS)
def test_square(kind):
    rng = np.random.default_rng(6)
    with ultra_arm.Beside(kind, only=('square',)) as b:
        for spot, grain in ((0, 0), (3, 0), (32, 0), (0, 5), (0, 20), (24, 7)):
            q, t, x, y = ultra_arm.shown.Square(ultra_arm.shown.size(spot, grain)), 1000, 5000, 4000
            for k in range(60):
                dx, dy = (int(v) for v in rng.normal(0, (3, 40, 300)[k // 20], 2))
                t, x, y = t + int(rng.choice((16, 17, 33, 250))), x + dx + int(rng.normal(0, 30)), y + dy + int(rng.normal(0, 30))
                q.step(t, x, y, bool(k % 7), dx, dy)
    assert len(b.calls['square']) == 360

@pytest.mark.parametrize('dark', [3, 40])
@pytest.mark.parametrize('case', ['turn:hard:200', 'bird:clear:25:0.5+press'])
def test_a_press_on_a_black_picture_waits(case, dark):
    b = ultra_arm.follow(case, 3324, only=('step',), spoil=lambda k, p: light(p, 0) if k < dark else p)
    assert b.calls['step'] and b.whole.ints(b.whole.sym['tracker'] + 4 * ultra_arm.TRACKER.index('whole'), 1)[0] > 0

@pytest.mark.parametrize('at', [(0, 27), (639, 452), (3, 240), (320, 450)])
def test_a_press_at_the_edge(at):
    pyramids, times, _, band = ultra_arm.scene('turn:hard:200', 3324)
    with ultra_arm.Beside(only=('step',)) as b:
        t = anchor.Tracker(at, band=band)
        for p, time in zip(itertools.islice(pyramids, 20), times):
            t.step(p, time)
    assert len(b.calls['step']) == 20

@pytest.mark.parametrize('kind', KINDS)
def test_a_press_outside_of_the_picture_writes_nowhere_else(kind):
    """It is brought into the picture before (ultratrack/follow/ultra.c, start), but the blocks have to stand it too."""
    e = ultra_arm.Ultra(kind)
    p = next(ultra_arm.scene('turn:hard:200', 3324)[0])
    e.open(p)
    beyond = []
    def row(uc, *_):
        beyond.extend(v for v in (uc.reg_read(arm_const.UC_ARM_REG_R1), uc.reg_read(arm_const.UC_ARM_REG_R2)) if not 0 <= v <= 320)
    at = e.sym['number_row'] & ~1
    e.uc.hook_add(UC_HOOK_CODE, row, begin=at, end=at)
    for x, y in (708, 240), (1000, 240), (-300, 240), (320, 700), (320, -200), (900, 900):
        for right, left in (0, 0), (40, 0):
            e.run('begin_tracker', (x + right) * 16, y * 16)
            e.run('step_tracker', 1000)
    assert not beyond

def test_uneven_times_and_long_gaps():
    """Pictures that come late, twice at the same time, and not at all for seconds; while the subject is there and while it is not."""
    rng = np.random.default_rng(5)
    for case in 'runner:hard:50', 'walkhidden:hard:800', 'bird:trees:45':
        pyramids, _, start, band = ultra_arm.scene(case, 3324)
        with ultra_arm.Beside(only=('step',)):
            t, time = anchor.Tracker(start, band=band), 1_900_000_000
            for p in pyramids:
                t.step(p, time)
                time += int(rng.choice((0, 1, 16, 17, 33, 250, 700, 4000), p=(.05, .05, .3, .3, .15, .1, .03, .02)))

def test_a_difference_of_the_tracker_is_found():
    pyramids, times, start, band = ultra_arm.scene('turn:hard:200', 3324)
    with ultra_arm.Beside(only=('step',)) as b, pytest.raises(AssertionError, match='Python'):
        t = anchor.Tracker(start, band=band)
        t.step(next(pyramids), times[0])
        b.whole.put(b.whole.sym['tracker'] + 4 * ultra_arm.TRACKER.index('px'), 5000)
        t.step(next(pyramids), times[1])

def test_the_quick_check_finds_what_it_is_for(monkeypatch):
    a = 'turn:hard:200', 3324, 'neon', False
    follow = ultra_arm.follow
    def spoilt(*b, **kw):
        r = follow(*b, frames=2, **kw)
        r.arm.uc.mem_write(r.arm.sym['ULTRA_END'], b'\1')
        return r
    monkeypatch.setattr(ultra_arm, 'follow', lambda *b, **kw: follow(*b, frames=2, **kw))
    assert ultra_arm.job(a)[1] is None and 0 < ultra_arm.job(a)[2] < 4096
    monkeypatch.setattr(ultra_arm, 'follow', spoilt)
    assert 'outside' in ultra_arm.job(a)[1]
    monkeypatch.setattr(ultra_arm.Ultra, 'open', lambda s, p: s.uc.emu_start(0x7000000, 0x7000004))      # no code there
    monkeypatch.setattr(ultra_arm, 'follow', follow)
    with pytest.raises(Exception):
        ultra_arm.job(a)

def test_a_difference_is_found():
    with ultra_arm.Beside() as b, pytest.raises(AssertionError, match='Python'):
        m, p = anchor.SceneMotion(), next(ultra_arm.scene('turn:hard:200', 3324)[0])
        m.step(p)
        b.arm.uc.mem_write(b.arm.sym['kept'], bytes(1000))
        m.step(light(p, .9))

def test_the_simulator_can_share_colour_as_the_camera_does():
    levels = {w: np.random.default_rng(w).integers(0, 256, (w * 3 // 4, w, 3)).astype(np.uint8) for w in ultra_arm.WIDTHS}
    own, camera = anchor.as_camera(levels), ultra_arm.as_camera(levels)
    assert all((own[w] == camera[w]).all() and (own[w][..., 1:] != levels[w][..., 1:]).any() for w in levels)

def test_there_is_memory_left_for_the_tracker_itself():
    s = ultra_arm.Ultra().sym
    own = [a for n, a in s.items() if s['ULTRA'] <= a < s['ULTRA_END'] and not n.startswith('MARK')]
    assert s['MARK_3'] - s['ULTRA_LAST'] > 21 << 10, own

# x, y, half width and height at 320 wide, tone, rectangle: found by work on what makes a press dear, as no scene comes near its 14.0 million
DEAR = [(174.9, 186.1, 8.0, 40.0, (187.3, 184.4, 148.4), False),
          (177.1, 152.6, 25.0, 40.0, (119.5, 100.1, 92.1), True),
          (157.3, 116.6, 40.0, 25.0, (53.6, 159.6, 178.2), False),
          (188.7, 101.6, 4.4, 14.0, (156.5, 182.3, 100.3), True),
          (235.4, 175.3, 4.6, 2.0, (62.6, 149.1, 170.4), False),
          (83.9, 79.8, 25.0, 14.0, (18.4, 43.3, 199.7), True),
          (107.6, 135.9, 3.9, 33.8, (102.0, 61.3, 122.8), True)]

def dear_picture():
    yy, xx = np.mgrid[:240, :320]
    a = np.empty((240, 320, 3))
    a[:] = (57.2, 132.8, 153.7)
    a[..., 0] += 20.0 * (xx - 160) / 160
    for x, y, rx, ry, tone, rectangle in DEAR:
        a[(abs(xx - x) <= rx) & (abs(yy - y) <= ry) if rectangle else ((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2 <= 1] = tone
    a = np.clip(a + np.random.default_rng(922106466).normal(0, 8.0, a.shape), 0, 255)
    levels = {320: a}
    for w in 160, 80, 40:
        b = levels[2 * w]
        levels[w] = (b[::2, ::2] + b[1::2, ::2] + b[::2, 1::2] + b[1::2, 1::2]) / 4
    p = anchor.Pyramid.of(ultra_arm.as_camera({w: v.astype(np.uint8) for w, v in levels.items()}), 27)
    p.band = 27
    return p, tuple(int(v * 32) for v in (180.1, 97.9))

def harsh(half, seed, share):
    """A box of one extreme colour, `half` samples of the picture 320 wide, and `share` of all around it of the opposite one."""
    rng, yy, xx = np.random.default_rng(seed), *np.mgrid[:240, :320]
    a = np.empty((240, 320, 3)); a[:] = 0, 0, 0
    a[np.kron(rng.random((60, 80)) < share, np.ones((4, 4))) > 0] = 255, 255, 255
    a[(abs(xx - 160) <= half + 8) & (abs(yy - 120) <= half + 8)] = 0, 0, 0
    a[(abs(xx - 160) <= half) & (abs(yy - 120) <= half)] = 255, 255, 255
    levels = {320: a}
    for w in 160, 80, 40:
        b = levels[2 * w]
        levels[w] = (b[::2, ::2] + b[1::2, ::2] + b[::2, 1::2] + b[1::2, 1::2]) / 4
    return anchor.Pyramid.of(ultra_arm.as_camera({w: v.astype(np.uint8) for w, v in levels.items()}), 27)

@pytest.mark.parametrize('kind', KINDS)
def test_the_largest_sums_fit(kind):
    """Spots of all sizes and surroundings with the largest differences there are: nothing leaves 32 bits."""
    radii = set()
    with ultra_arm.Beside(kind, only=('press', 'spots')):
        for k, (half, share) in enumerate([(32, 0), (32, .1), (30, .5), (26, .02), (20, 1), (14, .3), (6, .05)]):
            p, at = harsh(half, k, share), (160 * 32, 120 * 32)
            spot, x, y, _ = ultra_arm.press.spot(p, *at)
            tones = ultra_arm.blob.Tones(p, x, y, spot)
            for s in (spot, tones):
                radii.add(s.r)
                if s.r:
                    s.find(p, x + 40, y, 20)
    assert 32 in radii, radii

@pytest.mark.parametrize('kind', KINDS)
def test_the_largest_changes_of_light(kind):
    with ultra_arm.Beside(kind, only=('looks',)) as b:
        for before, now in (256, 65536), (65536, 256), (4096, 65536), (256, 256):
            t = anchor.Tracker((320, 240))
            t.pyramid, t.light, t.gap, t.ex, t.ey, t.spent = harsh(20, 1, .4), now, 0, 320 * 16, 240 * 16, {}
            look = anchor.Look(t.pyramid, 320 * 16, 240 * 16, before)
            for scale in anchor.INNER, anchor.OUTER, anchor.WIDE:
                for loose in False, True:
                    t.surface(look, scale, 300 * 16, 250 * 16, 8, 8, loose)

def test_no_vector_access_relies_on_the_stack(monkeypatch):
    """Accesses marked :64 fail on the camera if the address is no multiple of 8; Unicorn does not check that. So: a stack that is off by 4."""
    with open(os.path.join(ultra_arm.follow_arm.BUILT, 'neon.asm')) as f:
        marked = {int(m[1], 16): (m[2], int(m[3]) // 8) for m in re.finditer(r'^ *([0-9a-f]+):.*\[(\w+) :(\d+)\]', f.read(), re.M)}
    met, wrong = set(), set()
    with ultra_arm.Beside(only=('press', 'spots', 'scene', 'looks')) as b:
        def access(uc, at, *_):
            register, size = marked[at]
            met.add(at)
            if uc.reg_read(getattr(arm_const, 'UC_ARM_REG_' + register.upper())) % size:
                wrong.add(hex(at))
        for at in marked:
            b.arm.uc.hook_add(UC_HOOK_CODE, access, begin=at, end=at)
        monkeypatch.setattr(ultra_arm.tracker, 'STACK_LEN', ultra_arm.tracker.STACK_LEN - 4)
        pyramids, times, start, band = ultra_arm.scene('bird:trees:90', 3357)
        t = anchor.Tracker(start, band=band)
        for p, time in zip(itertools.islice(pyramids, 12), times):
            t.step(p, time)
        t.surface(t.first, ultra_arm.anchor.INNER, t.ex, t.ey, 8, 8, True)          # loose: compare_eight()
    assert met == set(marked) and not wrong

def two_spots(rng):
    """(picture, half sizes, places at 320 wide): a spot and another like it before something nearly plain."""
    yy, xx = np.mgrid[:240, :320]
    ground, tone = rng.integers(60, 200, 3), rng.choice((-1, 1), 3) * rng.integers(20, 50, 3)
    a = np.empty((240, 320, 3)); a[:] = ground
    rx, ry = rng.integers(5, 26, 2)
    x, y = rng.integers(110, 210), rng.integers(90, 150)
    side = rng.uniform(0, 2 * np.pi), rng.uniform(1.9, 3.2) * max(rx, ry)
    u, v = int(x + side[1] * np.cos(side[0])), int(y + side[1] * np.sin(side[0]))
    for i, j in (x, y), (u, v):
        a[((xx - i) / rx) ** 2 + ((yy - j) / ry) ** 2 <= 1] = ground + tone
    levels = {320: np.clip(a + rng.normal(0, 2, a.shape), 0, 255)}
    for w in 160, 80, 40:
        b = levels[2 * w]
        levels[w] = (b[::2, ::2] + b[1::2, ::2] + b[::2, 1::2] + b[1::2, 1::2]) / 4
    return anchor.Pyramid.of(ultra_arm.as_camera({w: v.astype(np.uint8) for w, v in levels.items()}), 27), (rx, ry), (x, y), (u, v)

@pytest.mark.parametrize('kind', (*KINDS, 'near'))
def test_the_search_for_a_spot_leaves_the_part_that_was_done_first(kind):
    """The likely part of the window is weighed first, the rest only if the search comes there (have() in ultra_blob.c). Expected up to two half sizes beside a
    large spot and with a small reach it does; also with another spot known, which is then taken out of what comes after it."""
    rng, grown, both, many = np.random.default_rng(5), 0, 0, kind in ('neon', 'near')
    with ultra_arm.Beside(kind, only=('spots',)) as b:
        for _ in range(150 if many else 25):
            p, half, at, other = two_spots(rng)
            spot = ultra_arm.blob.Blob(p, 32 * at[0] + 16, 32 * at[1] + 16)
            if not spot.r:
                continue
            for count in 0, 5:
                if count:
                    mate = [32 * (v - w) for v, w in zip(other, at)] + [1000, 0, 0, count]
                    spot.mates = [ultra_arm.blob.Mate(*mate, spot.mass)]
                    if not ultra_arm.blob.FLOCK:
                        spot.mate = ultra_arm.blob.Mate(*mate)
                        spot.arm = spot.arm[:48] + np.array(mate, '<i4').tobytes()             # behind `light`, last in struct blob
                for _ in range(3):
                    spot.time = 1033
                    x, y = (int(32 * v + 16 + 32 * spot.r * rng.uniform(-2, 2)) for v in at)
                    r = spot.find(p, x, y, int(rng.choice((1, 3, 8))))
                    more = b.arm.ints(b.arm.sym['grown'], 1)[0]
                    grown, both = grown + more, both + bool(more and r and count)
    assert grown > (50 if many else 5) and both > (5 if many else 0), (grown, both)

def test_the_dearest_searches_for_a_spot():
    """A large bird before trees: they were 6.6 and 6.1 million before best_in_row()."""
    b = ultra_arm.follow('bird:trees:90', 3357, frames=58, only=('spots',), count=True)
    assert max(b.calls['Blob.find'])[0] < 3.5e6 and max(b.calls['Tones.find'])[0] < 3e6

def test_the_dearest_press():
    """With the tones; the scene and the looks need 1 million more."""
    p, at = dear_picture()
    with ultra_arm.Beside('neon', only=('press', 'spots'), count=True) as b:
        spot, x, y, _ = ultra_arm.press.spot(p, *at)
        ultra_arm.blob.Tones(p, x, y, spot)
        most = b.calls['press'][0][0] + b.calls['Tones'][0][0]
    assert 12e6 < most < 15e6, most

def test_the_dearest_steps():
    """A whole step, without the 0.5 million of the hooks around it: the press of dear_picture(), and the search for a large bird before trees."""
    p, at = dear_picture()
    with ultra_arm.Beside('neon', only=('step',), count=True) as b:
        ultra_arm.anchor.Tracker((at[0] / 16, at[1] / 16)).step(p, 1000)
    assert 12e6 < b.calls['step'][0][0] < 14.5e6
    b = ultra_arm.follow('bird:trees:90', 3357, frames=40, only=('step',), count=True)
    assert max(n for n, *_ in b.calls['step'][1:]) < 7.5e6

def test_the_dearest_presses_of_the_scenes():
    b = ultra_arm.follow('smallwalk:hard:16+press', 3327, frames=1, count=True)
    assert b.calls['press frame'][0][0] < 13e6
