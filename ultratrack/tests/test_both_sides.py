"""ultratrack/sim/rebuild/both_sides.py: a small step to each side of the held distance, then on the way that is sharper. + is nearer."""
import os, sys
import pytest
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sim', 'rebuild')]
import both_sides as b

hill = lambda at: lambda x: -((x - at) / 4) ** 2
P = b.Plan('', 2.5, 2.5, 10, 10)

@pytest.mark.parametrize('at', (-6, -3, 3, 6))
def test_finds_a_hill_on_either_side(at):
    goal, places = b.search(P, hill(at), hill(at), .01)
    assert goal == pytest.approx(at, abs=.1)
    assert all(abs(x) <= 10 for x in places)

def test_stays_when_it_is_sharp_already_or_nothing_is_clear():
    assert b.search(P, hill(0), hill(0), .01)[0] == 0
    assert b.search(P, lambda x: 0., lambda x: 0., .01)[0] == 0

def test_never_beyond_the_range():
    goal, places = b.search(b.Plan('', 2.5, 2.5, 10, 5), hill(-9), hill(-9), .01)
    assert goal == 0 and min(places) == -5

def test_both_must_agree():
    assert b.search(P, hill(-6), hill(0), .01, both=True)[0] == 0
    assert b.search(P, hill(-6), hill(-6), .01, both=True)[0] == pytest.approx(-6, abs=.1)
