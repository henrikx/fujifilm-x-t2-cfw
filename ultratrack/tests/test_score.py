"""The shared marks (ultratrack/sim/score.py)."""
import pytest
import score
from score import Seen

def seen(states, focus=None, **kw):
    """o: on the spot, x: 100 px off, b: 30 px off (beside it), -: lost, h: hidden and lost, H: hidden and a match reported."""
    at = {'o': (300, 240), 'x': (400, 240), 'b': (330, 240)}
    return [Seen(33 * i, 300, 240, 80, s not in 'hH', at.get(s, (400, 240)), s not in '-h', focus and focus[i], **kw) for i, s in enumerate(states)]

@pytest.mark.parametrize('states, outcome', [
    ('oooooo', 'kept'), ('oo--oo', 'kept'), ('oo---oo', 'back'), ('oooo---', 'lost'), ('oooo--', 'kept'), ('ooxooo', 'back'), ('oooxx', 'drift'),
    ('ooobb', 'slip'), ('oohhhoo', 'kept'), ('oohhhh', 'kept'), ('ooHHHH', 'drift'), ('ooHHoo', 'back'), ('------', 'lost'), ('o--o--o', 'kept')])
def test_outcomes(states, outcome):
    assert score.score(seen(states)).outcome == outcome

def test_giving_up_is_not_rewarded():
    s = score.score(seen('oo' + '-' * 18 + 'oo'))
    assert s.outcome == 'back' and s.miss == 33 * 18 and s.lost == 18 / 22 and s.wrong == 0

def test_blinks_are_counted():
    assert score.score(seen('o--o-o')).blinks == 3
    assert score.score(seen('o---o-o')).blinks == 1

def test_focus_updates_are_told_from_a_right_focus():
    never = score.score(seen('oooo', [(False, True)] * 4))
    assert never.right == 1 and never.updates == 0
    assert score.score(seen('oooo', [(True, True), None, (True, False), None])).right == .5

def test_a_spot_at_the_edge_does_not_count_but_a_match_elsewhere_after_it_left_does():
    a = [Seen(33 * i, x, 240, 80, x < 640, (min(x, 600), 240), found) for i, (x, found) in enumerate([(500, True), (590, True), (630, False), (700, False)])]
    assert score.score(a).outcome == 'kept' and score.score(a).judged == 2
    a[-1].found, a[-1].at = True, (300, 240)
    assert score.score(a).outcome == 'drift'

def test_jitter_is_against_the_spot():
    a = [Seen(33 * i, 100 + 9 * i, 240, 80, True, (100 + 9 * i, 240), True) for i in range(8)]
    assert score.score(a).jitter == 0
    for i, s in enumerate(a):
        s.at = s.at[0] + 4 * (i % 2), 240
    assert score.score(a).jitter == 4

def test_worse_cases_are_listed():
    kept, lost = score.score(seen('oooo')), score.score(seen('o---'))
    text = score.not_as_good([('case', {'stock': kept, 'new': lost})], ['stock', 'new'])
    assert "stock but not new: 1 {'case': 1}" in text
    assert 'case' in score.table([('case', {'stock': kept, 'new': lost})], ['stock', 'new'])

def test_focus_marks():
    def run(errors, step=33):
        return [score.Seen(step * i, 320, 240, 80, True, (320, 240), True, (True, e is not None and abs(e) <= 1, e)) for i, e in enumerate(errors)]
    s = score.score(run([None, 0, 0, -3, -3, 0, 0, 0, 0, 0, 0]))
    assert s.error == 0 and s.soft == 66 and s.behind == .2 and s.jumps == pytest.approx(2 / .33)
    assert score.score(run([0.] * 5 + [2.] * 5)).soft == 5 * 33
    assert score.focus_table([('a', {'x': s})], ['x']).count('\n') == 3
    old = score.score([score.Seen(33 * i, 320, 240, 80, True, (320, 240), True, (True, True)) for i in range(5)])
    assert old.right == 1 and old.error is None
