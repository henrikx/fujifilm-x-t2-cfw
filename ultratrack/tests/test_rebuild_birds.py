"""The bird in the sky (ultratrack/sim/rebuild/birds.py)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import birds

def test_truth_is_on_the_dark_body_and_the_branch_hides_it():
    out = birds.frames(3, 'clear', 65, length=500, noise=0)
    for f in out:
        assert f.image[int(f.y), int(f.x), 0] < 90 and f.image[40, 5, 0] > 140
    hidden = [not f.visible for f in birds.frames(3, 'branch', 65, rate=30)]
    assert 6 <= sum(hidden) <= 25 and not hidden[0]

def test_bird_wanders_but_mostly_stays_in_the_picture():
    for seed in range(4):
        out = birds.frames(seed, 'clear', 50, rate=30)
        assert np.mean([f.visible for f in out]) > .8 and max(np.ptp([f.x for f in out]), np.ptp([f.y for f in out])) > 40

def test_a_bird_before_leaves_at_the_press_and_one_of_two_tones():
    f = birds.frames(2, 'start', 60, length=400)[0]
    x, y = int(f.x), int(f.y)
    around = f.image[y - 60:y + 60, x - 60:x + 60, 0].astype(float)
    assert around.std() > 15 and f.image[..., 0].std() > 15
    f = birds.frames(2, 'tones', 90, length=100)[0]
    x, y = int(f.x), int(f.y)
    near = f.image[y - 45:y + 45, x - 45:x + 45, 0]
    assert near[40:50, 40:50].max() > 200 and near.min() < 80
