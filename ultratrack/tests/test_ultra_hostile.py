"""UltraTrack's building blocks with pictures and places that are made to break them: they have to end, write only into their own memory, and the plain and the NEON
code have to agree."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import ultra_arm
from ultra_arm import LOOKS, LOOK_BYTES, ROOM, SPOTS, SPOT_BYTES, chase

OUT, GRAIN, AT = ROOM + 0x40, ROOM + 0x80, ROOM + 0xc0

def picture(rng, w, kind, x, y):
    """4:2:2 bytes: noise, only 0 and 255, one colour, a chessboard, stripes, or a bird at (x, y) in the sky."""
    h, size = w * 3 // 4, int(rng.integers(1, 9))
    v, u = np.mgrid[:h, :2 * w]
    if kind < 2:
        a = rng.integers(0, 256, (h, 2 * w))
        return (a if not kind else a // 128 * 255).astype(np.uint8)
    a = np.tile(rng.choice([0, 128, 200, 255], 4), (h, w // 2))
    other = [None, None, None, (u // 2 // size + v // size) % 2, u // 2 // size % 2, np.hypot(u // 2 - x * w // 10240, v - y * w // 10240) < size * w / 160][kind]
    return (a if other is None else np.where(other, np.tile(rng.choice([0, 60, 128, 255], 4), (h, w // 2)), a)).astype(np.uint8)

def run(seed, arms, frames=5, outside=0):
    """One press. outside: 1/16 pixel that the press can be beside the picture."""
    rng, shape = np.random.default_rng(seed), seed % 3 + 1
    side, band = 107 * (shape == 3) * 16, (60 if shape == 1 else 27) * 16
    x, y = int(rng.integers(side - outside, 10240 - side + outside)), int(rng.integers(band - outside, 7680 - band + outside))
    for arm in arms:
        for name in 'left_out', 'scene', 'expected', 'square':              # the starter clears our memory
            arm.uc.mem_write(arm.sym[name], bytes(4 if name == 'left_out' else 24))
        arm.run('begin_scene')
    def both(name, *a, out=(), n=0):
        r = [(arm.run(name, *a)[0] if n else arm.run(name, *a) and 0, *(v for at, k in out for v in arm.ints(at, k))) for arm in arms]
        assert r[0] == r[-1], (seed, name, a)
        return r[0]
    near = lambda by=600: (int(x + rng.integers(-by, by)), int(y + rng.integers(-by, by)))
    for f in range(frames):
        kind, light = int(rng.integers(6)), int(rng.integers(256, 65536)) if f == 3 else 4096
        for k, w in enumerate(ultra_arm.WIDTHS):
            data = picture(rng, w, kind, x, y).tobytes()
            for arm in arms:
                arm.uc.mem_write(chase.IMAGES + chase.IMAGE_LEN * (k + 1), data)
        for arm in arms:
            arm.put(ROOM, *(chase.IMAGES + chase.IMAGE_LEN * (k + 1) for k in range(4)))
            arm.put('picture_light', light)
            arm.put('expected', x, y, 300, -200, 40, 0)
            arm.put(AT, x, y)
        both('open_pyramid', ROOM, shape)
        both('move_scene', AT, f % 2, OUT, out=[(OUT, 3), ('scene', 15)])
        if not f:
            x, y = both('press_spot', SPOTS, GRAIN, AT, out=[(AT, 2), (SPOTS, 1), (GRAIN, 1)])[1:3]
            for arm in arms:
                if 'begin_flock' in arm.sym: arm.run('begin_flock', SPOTS)   # as meet() does at each press, before anything is looked for (ultra.c): no block may see how many others there are before that
            both('new_tones', SPOTS + SPOT_BYTES, x, y, SPOTS, out=[(SPOTS + SPOT_BYTES, 4)])
            for slot in 0, 1:
                both('take_look', LOOKS + slot * LOOK_BYTES, x, y, 4096, out=[(LOOKS + slot * LOOK_BYTES, 11)])
            continue
        for k in 0, 1:
            spot = SPOTS + k * SPOT_BYTES
            both('find_spot', spot, *near(), int(rng.integers(0, 320)), *near(3000), 1000 + 20 * f, OUT, out=[(spot, 17)], n=1)
            if arms[0].ints(spot, 1)[0]:
                both('spot_there', spot, *near(3000), n=1)
        both('learn_tones', SPOTS + SPOT_BYTES, *near(), f % 2, out=[('tones', 1536)])
        both('look_around', LOOKS, LOOKS + LOOK_BYTES, *near(9000), 12, OUT, out=[(OUT, 5)])
        both('far_places', LOOKS, LOOKS + LOOK_BYTES, 32, 20, f % 3, f % 2, OUT, n=1)
        both('partly', LOOKS, *near(3000), 12, 1, -300, 40, 1, OUT, out=[(OUT, 4)])
        if arms[0].ints(GRAIN, 1)[0]:
            both('find_grain', GRAIN, *near(3000), 40, 5, OUT, out=[(OUT, 2)], n=1)
    for arm in arms:
        assert arm.others() == arm.before, seed

KINDS = ('neon', 'plain'), ('near', 'near-plain')                 # the short file; the long one, with FLOCK and AFTER_BLUR

@pytest.mark.parametrize('kinds', KINDS)
def test_hostile_pictures(kinds):
    arms = [ultra_arm.Ultra(k) for k in kinds]
    for seed in range(30):
        run(seed, arms)
    assert max(arm.stack() for arm in arms) < 2048

def test_a_press_beside_the_picture():
    """What lies behind the numbers of the tones is not theirs."""
    arm = ultra_arm.Ultra('neon')
    arm.uc.mem_write(arm.sym['left_out'], bytes(4))
    arm.put(ROOM, *(chase.IMAGES + chase.IMAGE_LEN * (k + 1) for k in range(4)))
    arm.run('open_pyramid', ROOM, 2)
    arm.uc.mem_write(SPOTS, bytes(2 * SPOT_BYTES))
    before = arm.array(arm.sym['around'], (0x1a58,), 'u1')
    arm.run('new_tones', SPOTS + SPOT_BYTES, 1500 * 16, 240 * 16, SPOTS)
    assert (arm.array(arm.sym['around'], (0x1a58,), 'u1') == before).all()

def press(seed, arms, frames=14):
    """Whole presses through begin_tracker and step_tracker, with a clock that stands still, goes back or jumps, and pictures of one colour, also the first ones."""
    rng, time = np.random.default_rng(seed), int(np.random.default_rng(seed + 1).integers(1 << 32))
    states, shape, blind = set(), seed % 3 + 1, seed % 4 == 3
    for f in range(frames):
        begins = not f or rng.integers(12) == 0
        if begins and not rng.integers(4):
            shape = int(rng.integers(1, 4))
        side, band = 107 * (shape == 3), 60 if shape == 1 else 27
        if begins:
            x, y = int(rng.integers(side, 640 - side)) * 16, int(rng.integers(band, 480 - band)) * 16
            kind = int(rng.integers(6))
        time += int(rng.choice([20, 20, 20, 0, 40, 200, 600, 5000, 2 ** 31 - 1, -20, -3000]) if seed % 2 else 20)
        now = 2 if blind and f < 6 or rng.integers(8) == 0 else int(rng.integers(6)) if rng.integers(3) == 0 else kind
        look = np.random.default_rng(seed if rng.integers(4) else f)                 # mostly the same picture again
        for k, w in enumerate(ultra_arm.WIDTHS):
            data = picture(look, w, now, x, y).tobytes()
            for arm in arms:
                arm.uc.mem_write(chase.IMAGES + chase.IMAGE_LEN * (k + 1), data)
        out = []
        for arm in arms:
            arm.put(ROOM, *(chase.IMAGES + chase.IMAGE_LEN * (k + 1) for k in range(4)))
            arm.run('open_pyramid', ROOM, shape)
            if begins:
                arm.run('begin_tracker', x, y)
            arm.run('step_tracker', time & 0xffffffff)
            out.append(arm.ints('tracker', 48))
        assert out[0] == out[-1], (seed, f)
        states.add(out[0][2])
        assert 16 * side <= out[0][0] <= 16 * (640 - side) and 16 * band <= out[0][1] <= 16 * (480 - band), (seed, f, out[0][:3])
    for arm in arms:
        assert arm.others() == arm.before, seed
    return states

@pytest.mark.parametrize('kinds', KINDS)
def test_whole_presses(kinds):
    arms = [ultra_arm.Ultra(k) for k in kinds]
    states = set().union(*(press(seed, arms) for seed in range(10)))
    assert len(states) > 1 and max(arm.stack() for arm in arms) < 2048
