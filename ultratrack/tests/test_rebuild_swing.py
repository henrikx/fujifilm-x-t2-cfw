"""UltraTrack in fast swings: jolts too wide or too blurred for the scene's movement."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import against, anchor, ultra

# Right with a colour for every pixel (COLOUR=full pytest ...), wrong since two pixels share theirs as in the camera; ultratrack/docs/ultratrack.md, "With the camera's colour"
SHARED_COLOUR = pytest.mark.xfail(anchor.CAMERA_COLOUR, reason='lost with the colour as the camera has it', strict=True)

def outcome(case, seed):
    sc, rs = ultra.run(case, seed)
    return against.fault(against.seen(dict(truth=sc['truth'], out=[(r.x, r.y, int(r.state == anchor.LOCKED)) for r in rs])), int(sc['band']))

@pytest.mark.parametrize('case,seed', [('turn:hard:200', n) for n in (3300, 3310, 3320, 3323)])
def test_a_jolt_costs_no_more_than_two_frames(case, seed):
    assert outcome(case, seed) is None

import photos
WITH_PHOTOS = pytest.mark.skipif(not os.path.exists(os.path.join(photos.FOLDER, 'delta_2', 'delta_2.rgb')), reason='ultratrack/scene/fetch_photos.py')

@WITH_PHOTOS
def test_a_photographed_thing_is_where_the_marks_say():
    """The bright lamp of delta_2.3, 20 pixels, at the place of the marks before and after a turn with roll."""
    for camera, roll in ((0, 0), 0), ((-150, 40), 8):
        p = photos.Photo('delta_2', 3, 1, lambda t: camera, (320, 240), lambda t: roll, noise=0)
        f = p.frame(0)
        y, x = np.mgrid[-14:15, -14:15]
        part = f.image[int(f.y) - 14:int(f.y) + 15, int(f.x) - 14:int(f.x) + 15].sum(2).astype(float)
        part = np.where(part > np.percentile(part, 75), 1, 0)
        assert abs((part * x).sum() / part.sum()) < 5 and abs((part * y).sum() / part.sum()) < 8
        assert np.hypot(f.x - 320 + camera[0], f.y - 240 + camera[1]) < 25

@WITH_PHOTOS
@pytest.mark.parametrize('case', ['meadow_2.0', 'wide_street_01.0', 'delta_2.3'])
def test_a_press_beside_something_unlike_all_around_it_takes_it(case):
    """A white flower in leaves, a sign before a tree, a lamp: no more fine detail than around, but another tone."""
    import bench, press
    sc = ultra.scene(f'photo:{case}:0', 3300)
    x, y = sc['truth'][0][1:3] + bench.press_beside(3301)
    _, u, v, _ = press.spot(ultra.levels(sc, 0), int(x) * 16, int(y) * 16)
    assert np.hypot(u / 16 - sc['truth'][0][1], v / 16 - sc['truth'][0][2]) <= 8

@WITH_PHOTOS
@pytest.mark.parametrize('case,seed', [('delta_2.3:120', 3380), ('meadow_2.0:120', 3380), ('meadow_2.0:60', 3380), ('immenstadter_horn.0:120', 3380),
                                       ('immenstadter_horn.0:120', 3381), ('meadow_2.2:120', 3380)])
def test_what_stood_in_the_scene_is_held_by_it_through_the_blur_of_a_swing(case, seed):
    """Small things in photographs: smeared over 100 pixels they look like nothing, and other spots of their tone come by."""
    assert outcome('photo:' + case, seed) is None

@WITH_PHOTOS
@pytest.mark.parametrize('case,seed', [('delta_2.6', 3382), pytest.param('meadow_2.6', 3381, marks=SHARED_COLOUR), pytest.param('meadow_2.6', 3383, marks=SHARED_COLOUR), ('immenstadter_horn.5', 3382)])
def test_a_press_on_something_with_detail_of_its_own_is_not_moved(case, seed):
    import press
    sc = ultra.scene(f'photo:{case}:0', seed)
    x, y = (int(v) * 16 for v in sc['truth'][0][1:3])
    _, u, v, _ = press.spot(ultra.levels(sc, 0), x, y)
    assert max(abs(u - x), abs(v - y)) <= 2 * 16

@pytest.mark.parametrize('case,seed', [('hard', 3385), ('hard', 3390), pytest.param('hard', 3391, marks=SHARED_COLOUR), ('plain', 3384), ('plain', 3388)])
def test_a_walker_is_known_by_the_side_that_shows(case, seed):
    """Behind something it goes in and comes out over seven frames, and the side that shows is enough."""
    assert outcome(f'walkhidden:{case}:800', seed) is None

@WITH_PHOTOS
@pytest.mark.parametrize('case,seed', [pytest.param('immenstadter_horn.4:0', 3380, marks=SHARED_COLOUR), pytest.param('immenstadter_horn.4:0', 3381, marks=SHARED_COLOUR), ('meadow_2.3:0', 3380), ('wide_street_01.2:60', 3381)])
def test_a_small_thing_whose_middle_looks_different_in_every_frame_is_still_there(case, seed):
    assert outcome('photo:' + case, seed) is None

@pytest.mark.parametrize('case,seed', [('bird:branch:45+press', 3332), ('bird:branch:45', 3383), ('walkhidden:hard:800', 3386)])
def test_no_frame_costs_more_than_the_camera_has_time_for(case, seed):
    assert max(r.instructions for r in ultra.run(case, seed)[1]) <= 15_500_000        # the original's most is 16.7 million
