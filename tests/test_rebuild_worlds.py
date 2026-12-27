"""The synthetic scenes of the rebuild's bench."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sim', 'rebuild'))
import worlds, bench

def test_roll_turns_picture_and_truth_together():
    place = lambda t: (450, 200)
    a = worlds.World(1, 'plain', lambda t: (0, 0), place, noise=0, breathe=0).frame(0)
    b = worlds.World(1, 'plain', lambda t: (0, 0), place, noise=0, breathe=0, roll=lambda t: 5).frame(0)
    assert np.hypot(b.x - a.x, b.y - a.y) > 8
    def at(f, x, y):
        x, y = int(round(x)), int(round(y))
        return f.image[y - 5:y + 6, x - 5:x + 6].mean((0, 1))
    assert np.abs(at(a, a.x, a.y) - at(b, b.x, b.y)).max() <= 4
    assert np.abs(at(a, a.x, a.y) - at(b, a.x, a.y)).max() > 4

def test_cases_shake_unless_smooth_is_asked_for(monkeypatch):
    w, _, times = bench.make('turn:hard:60', 3)
    assert w.roll and np.ptp([w.roll(t) for t in times]) > .1
    monkeypatch.setattr(bench, 'SMOOTH', True)
    w, _, times = bench.make('turn:hard:60', 3)
    assert not w.roll

def test_the_hand_cannot_be_added_twice():
    path, _ = bench.with_tremor('a', lambda t: (0, 0))
    assert path(0) == (0, 0) and abs(path(400)[0]) + abs(path(400)[1]) > 0
    with pytest.raises(ValueError):
        bench.with_tremor('b', path)
