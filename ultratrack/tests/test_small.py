import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
import point_choice as pc
import small

def test_the_original_code_lays_out_25_areas_and_one_over_all():
    x = small.areas()
    assert len(x) == 26 and (x[0].width, x[0].height) == (420, 4 * 96)
    assert {(a.col, a.row) for a in x[:25]} == {(c, r) for c in range(4, 9) for r in range(1, 6)}
    assert x[1].x - x[0].x == 420 and x[25].width == 5 * 420

def test_smaller_and_free_areas_but_never_narrower_than_252():
    assert small.areas(cfg={0x5d41: 4})[1].x - small.areas(cfg={0x5d41: 4})[0].x == 240
    assert small.areas(mode=6, centre=(13, 6), size=0)[0].x - small.areas(mode=6, centre=(12, 6), size=0)[0].x == 210       # half a step
    one, = small.areas(rect=(3000, 2000, 160, 160))
    assert (one.width, one.height, one.id) == (252, 144, 200)

def test_strips_on_the_subject():
    d, ok = np.array([[1., 1, 200, 200]] * 3), np.ones((3, 4), bool)
    assert small.some_parts(d, ok, [0, 1]) == 1 and small.some_parts(d, ok, [2, 3]) == 200
    assert small.some_parts(d, ~ok, [0]) is None

def test_marks():
    m = small.marks([0., None, -10., 0.], [True] * 4)
    assert m['right'] == .75 and m['behind'] == .25 and m['read'] == .75
    assert small.marks([0.], [False])['right'] == 0             # sharp by chance, not on the subject

def test_a_large_subject_is_followed_and_read():
    case, size, out = small.run(('still:high', 48, 3, ['stock', 'fine:30'], 'easy', False))
    assert out['stock']['outcome'] == out['fine:30']['outcome'] == 'kept'
    assert out['stock']['focus']['small']['right'] > .8

def test_local_follows_a_small_subject_that_moves_against_the_scene():
    scene = small.Scene('moving:low', 16, 1)
    places, cost = small.follow(scene.frames, 'local')
    f, p = scene.frames[-1], places[-1]
    assert np.hypot(p[0] - f.x, p[1] - f.y) <= 8 and max(cost) < 1.3e6
