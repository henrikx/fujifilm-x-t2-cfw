"""The original follower code, as ultratrack/sim/chase.py drives it. Needs the firmware-derived files in work/."""
import struct
import numpy as np
import pytest
import chase, pan
from chase import Chase, Frame

RADIUS_ID = 0x165a9             # search radius, start kind 2, size step 3 (factory 60)
RADIUS_TABLE = 0x1a072f0 + 14 * 4   # where the code looks that id up

def follow(moves, seed=0, **kw):
    return pan.follow(pan.frames(pan.Scene(seed), moves, noise=0, breathe=0), **kw)

def errors(out):
    return [max(abs(r.x - f.x), abs(r.y - f.y)) for f, r in out]

def test_static_subject_stays_put():
    c, out = follow([0] * 6)
    assert max(errors(out)) == 0 and not any(r.lost for _, r in out)
    assert c.working_size == (320, 240) and c.radius == 60

def test_identical_runs_give_identical_results():
    run = lambda: [(r.x, r.y, r.score, r.status) for _, r in follow([0, 0, 24, 40, 24, 0])[1]]
    assert run() == run()

def test_slow_pan_is_followed():
    _, out = follow([0] + [16] * 12)
    assert max(errors(out)) <= 4 and not any(r.lost for _, r in out)

def test_one_step_within_the_radius_is_followed_and_beyond_it_is_not():
    assert errors(follow([0, 0, 112, 0, 0])[1])[-1] <= 4
    c, out = follow([0, 0, 160, 0, 0])
    assert all(r.lost for _, r in out[-3:])
    assert (out[-1][1].x, out[-1][1].y) == (out[0][1].x, out[0][1].y)     # stays where it was

def test_reacquires_when_the_subject_returns_after_giving_up():
    _, out = follow([0, 0, 200] + [0] * 33 + [-200, 0, 0])
    assert out[5][1].status == 2 and out[33][1].status == 1
    assert not out[-1][1].lost and errors(out)[-1] <= 4

def test_config_override_reaches_the_search():
    c, out = follow([0, 0, 160, 0, 0], cfg_overrides={RADIUS_ID: 100})
    assert c.radius == 100 and errors(out)[-1] <= 4

def test_code_patch_is_applied():
    c, _ = follow([0, 0], patches={RADIUS_TABLE: struct.pack('<I', 0x1662a)})
    assert c.radius == 80

@pytest.mark.parametrize('step,size', [(2, (160, 120)), (3, (320, 240)), (4, (640, 480))])
def test_size_step(step, size):
    c, out = follow([0, 0, 16], size_step=step)
    assert c.working_size == size and errors(out)[-1] <= 8

def test_frame_formats_agree():
    img = next(iter(pan.frames(pan.Scene(0), [0]))).image
    luma = img[:, :, 0]
    packed = chase.pack422(chase.to_ycc(luma))
    a, b = Chase(), Chase()
    for x, y in ((luma, packed), (luma, packed)):
        ra, rb = a.step(x), b.step(y)
        assert (ra.x, ra.y, ra.score) == (rb.x, rb.y, rb.score)

def test_kind_3_refuses_a_flat_start_area():
    c = Chase(start_kind=3)
    c.step(Frame(np.full((480, 640), 128, np.uint8)))
    assert not c.following

def test_motion_blur_loses_a_subject_inside_the_radius_and_the_third_limit_is_what_rejects_it():
    def run(cfg):
        source = pan.frames(pan.Scene(0), [0, 0, 80, 0], breathe=0)     # 20 px of blur on the pan frame
        return pan.follow(source, cfg_overrides=cfg)[1][-2][1]
    assert run({}).lost
    assert not run({0x53b9: 0xff, 0x53ba: 0xff}).lost
