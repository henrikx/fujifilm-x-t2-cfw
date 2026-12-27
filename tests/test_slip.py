import numpy as np
import pytest
from unicorn import UC_HOOK_CODE
import clip, slip

def test_picture_shows_the_subject_where_the_frame_says():
    s = slip.Scene(3, contrast=0, noise=0, path=slip.turn(40))
    for t in (0, 300, 700):
        f = s.frame(t)
        assert f.image.shape == (480, 640, 3) and (f.image[:60, :, 0] == 0).all()
        on = abs(f.image[int(f.y), :, 2].astype(int) - slip.RED) < 12
        x = np.nonzero(on)[0]
        assert abs((x[0] + x[-1]) / 2 - f.x) < 8 and abs(x[-1] - x[0] - slip.WIDTH) < 14

def test_turn_has_the_asked_speed_and_stays_in_the_picture():
    p = slip.turn(70)
    x = np.array([p(t)[0] for t in range(0, 3000, 5)])
    assert abs(np.abs(np.diff(x)).max() / 5 * 1000 - 70 * slip.PER_DEGREE) < 60
    assert np.abs(x).max() < 200

def test_contrast_is_the_spread_of_the_subject():
    s = slip.Scene(1, contrast=10, noise=0)
    f = s.frame(0)
    y, x = int(f.y), int(f.x)
    assert 5 < f.image[y - 40:y + 40, x - 50:x + 50, 0].std() < 15

def test_camera_knows_the_wide_format():
    c = clip.camera((6, 3))
    s = slip.Scene(1, contrast=25, noise=2)
    c.live_frame(s.frame(0))
    assert c.read(0x1c75c0c, 'B') == 1              # 16:9 for the follower
    assert c.following

def test_textured_subject_is_held():
    r = slip.run(slip.Scene(2, contrast=25, noise=2, path=slip.turn(20)), length=500)
    assert r.drift.max() < .5 and not r.outside.any() and r.lost.sum() == 0

def test_measures():
    f = [slip.Frame(None, 0, 100, 200), slip.Frame(None, 0, 110, 200), slip.Frame(None, 0, 120, 200)]
    at = [(100, 200), (110 + 44.8, 200), (120 + 134.4, 200)]
    r = slip.Path.of(f, at, [False, False, True], [(0, (100, 200))], start=(100, 200))
    assert np.allclose(r.drift, [0, 1, 3])
    assert r.outside.tolist() == [False, False, True]

def test_single_turn_moves_by_its_length_and_then_rests():
    p = slip.once(100, 90, start=200)
    assert p(100) == (0., 0.) and np.allclose(p(1000), (90, 0))
    x = np.array([p(t)[0] for t in range(150, 500)])
    assert abs(np.diff(x).max() * 1000 - 100 * slip.PER_DEGREE) < 60

def test_background_can_look_like_the_subject():
    s = slip.Scene(1, contrast=0, noise=0, gap=6)
    i = s.frame(0).image.astype(int)
    assert abs(i[240, 60:180, 0].mean() - slip.LUMA - 6) < 4 and abs(i[240, 100, 2] - slip.RED) < 8

def test_lens_goes_to_the_background_and_back():
    s = slip.Scene(1, contrast=20, noise=0, rack=(200, 600))
    spread = [s.frame(t).image[220:260, 290:350, 0].std() for t in (0, 400, 1000)]
    assert spread[1] < .5 * spread[0] and abs(spread[2] - spread[0]) < 3

@pytest.mark.parametrize('name, changes', [('stock', (False, True)), ('no update', (False, False)), ('no first look', (True, True))])
def test_templates_the_search_compares_with(name, changes):
    """The original compares with the first look and with the last match; the variants switch one of them off."""
    s = slip.Scene(1, contrast=25, noise=4, path=slip.turn(40))
    c, seen = clip.camera((6, 3), **slip.followers()[name]()), []
    look = lambda *_: seen.append([bytes(c.uc.mem_read(a, 256)) for a in (slip.FIRST, slip.LAST)])
    for a in (0x189951c, 0x18985c4):        # the searches as they begin: the first after a start, and all later ones
        c.uc.hook_add(UC_HOOK_CODE, look, begin=a, end=a)
    for k in range(7):
        c.live_frame(s.frame(k * 1000 / 60))
    assert len(seen) == 6
    assert tuple(seen[2][k] != seen[5][k] for k in (0, 1)) == changes

def test_larger_template():
    c = clip.camera((6, 3), **slip.followers()['template x2']())
    c.live_frame(slip.Scene(1, contrast=25).frame(0))
    assert c.read(c.params + 0x82, 'H') == 32 and c.following

def test_something_passes_in_front():
    s = slip.Scene(1, contrast=20, noise=0, hide=(200, 600))
    a, b, c = (s.frame(t).image[100:380].astype(float) for t in (100, 400, 700))
    assert np.abs(a - b).mean() > 30 and np.abs(a - c).mean() < 8

def test_restarts_are_told_with_their_distance():
    f = [slip.Frame(None, t, 300, 240) for t in (0, 100, 200)]
    r = slip.Path.of(f, [(300, 240)] * 3, [0, 0, 0], [(0, (300, 240)), (100, (389.6, 240))], start=(300, 240))
    assert r.starts == [0, 100] and np.allclose(r.start_off, [0, 2])

def test_shift_of_the_group_between_measurements():
    """Boxes are moved by the follower's change of focus point since the last measurement, less the subject's own."""
    f = [slip.Frame(None, k * 17, 320, 240) for k in range(9)]
    at = [(320, 240)] * 4 + [(320 + 89.6, 240)] * 5
    r = slip.Path.of(f, at, [0] * 9, [(0, (320, 240))], start=(320, 240))
    assert r.group_shift(every=5, true=[(320, 240)] * 9).tolist() == [0, 0, 0, 0, 2, 0, 0, 0, 0]
    assert r.group_shift(every=3, true=[(320, 240)] * 9).tolist() == [0, 0, 0, 0, 2, 2, 0, 0, 0]
