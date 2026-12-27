"""ultratrack/sim/rebuild/sharp_scenes.py: the range of a share, and that the fresh scenes hold what they should."""
import os, sys
import pytest
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sim', 'rebuild')]
import sharp_scenes as q, sharpness as sh

def test_interval():
    assert q.interval(0, 20) == pytest.approx((0, .168), abs=.002)
    assert q.interval(5, 20) == pytest.approx((.087, .491), abs=.002)
    assert q.interval(20, 20)[1] == 1

def test_depths_back_and_forth():
    assert sh.depths(2., q.at(2., 6)) == pytest.approx(-6)
    assert sh.depths(2., q.at(2., -4)) == pytest.approx(4)

@pytest.mark.skipif(not os.path.isdir(os.path.join(os.path.dirname(q.__file__), '..', '..', '..', 'work', 'scenes', 'photos')), reason='no photographs')
def test_fresh_scenes():
    for seed in 3, 4, 9:                                    # seeds that are not used for results
        s = q.Life(seed)
        assert s.moves == (seed % 3 == 0) == (s.ratio != 1)
        assert s.distance(s.end) == pytest.approx(s.d0 / s.ratio, abs=.05)
        assert sh.depths(s.d0, s.wall) < min(sh.depths(s.d0, s.d0 / s.ratio), 0) - 5
