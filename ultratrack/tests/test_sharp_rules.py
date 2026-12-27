"""ultratrack/sim/rebuild/sharp_rules.py: a subject that only becomes wider (it turns round) is not one that comes nearer."""
import os, sys
import numpy as np
import pytest
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sim', 'rebuild')]
import sharp_rules as r

TEXTURE = np.random.default_rng(3).uniform(60, 200, (40, 40))

def picture(wide, high):
    (i, f), (j, g) = ((i, at - i) for size in (wide, high) for at in [np.clip((np.arange(64) - 31.5) / size / 4 + 19.5, 0, 38.99)] for i in [at.astype(int)])
    rows = TEXTURE[j] * (1 - g[:, None]) + TEXTURE[j + 1] * g[:, None]
    return np.rint(rows[:, i] * (1 - f) + rows[:, i + 1] * f).astype(np.int32)

def ways(rule, wide, high, d0=2.):
    s = r.Signal(rule, d0); s.fine_wanted = False
    return {s.step(picture(*((1, 1) if i < 5 else (wide, high))), None, 5000 + 33 * i, 33, 0, (0, 0), 1) for i in range(60)} - {0}

CHOSEN = r.Rule(depths=4, gain=12, down=8)

@pytest.mark.parametrize('wide, high, way', ((1.2, 1.2, {1}), (.8, .8, {-1}), (1, 1, set()), (1.2, 1, set()), (.8, 1, set())))
def test_only_a_change_both_ways_counts(wide, high, way):
    assert ways(CHOSEN, wide, high) == way

def test_the_limit_follows_the_distance():                  # 6 %: 4 depths at 1 m, 1 at 4 m
    assert ways(CHOSEN, 1.07, 1.07, 1.) == {1}
    assert ways(CHOSEN, 1.07, 1.07, 4.) == set()
    assert ways(CHOSEN, 1.12, 1.12, 4.) == set()            # sharp all the same

def test_reads_as_before():
    img = picture(1, 1)
    assert (r.read(img, 28, 24, 280, 280) == r.ss.read(img, 28, 24, 280)).all()
