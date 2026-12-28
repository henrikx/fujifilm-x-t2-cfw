"""emulator/find_setting.py: the order of the values and the noise filter, on invented pictures of the memory (docs/tool-map.md)."""
import os, sys
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, 'emulator'), os.path.join(ROOT, 'tools')]
import find_setting as f

def test_order_repeats_each_value_and_is_not_regular():
    for n in 2, 3, 5:
        o = f.order(n, 3)
        assert all(o.count(k) >= 3 for k in range(n)), o
        assert any(a == b for a, b in zip(o, o[1:])), 'the same value twice in a row: what changes then is noise'
        assert not any(o == (o[:p] * len(o))[:len(o)] for p in range(1, len(o) // 2 + 1)), 'a period'
        assert len({(a, b) for a, b in zip(o, o[1:]) if a != b}) >= min(n * (n - 1), 2 * n - 2)
        assert o == f.order(n, 3)

def pictures(values, **rows):
    """rows: name -> function of (time, value) -> byte. The pictures, and the address of each name."""
    a = np.zeros((len(values), 64 + len(rows)), np.uint8)
    for k, fn in enumerate(rows.values()):
        a[:, 64 + k] = [fn(t, v) & 255 for t, v in enumerate(values)]
    return a, {name: 64 + k for k, name in enumerate(rows)}

def by_turns(values, first):
    """Two records written by turns: each holds the value of its last turn."""
    out, now = [], 0
    for t, v in enumerate(values):
        if t % 2 == first:
            now = 1 + v
        out.append(now)
    return out

def test_filter():
    values = f.order(3, 6)          # fewer times can be too few for a record that gets only every second value
    even, odd = by_turns(values, 0), by_turns(values, 1)
    rng = np.random.default_rng(1).integers(0, 256, len(values))
    a, at = pictures(values, code=lambda t, v: 5 * v + 1, raw=lambda t, v: v == 2, counter=lambda t, v: 7 * t, turns=lambda t, v: t % 2, noise=lambda t, v: int(rng[t]),
                     once=lambda t, v: t > 3, previous=lambda t, v: values[t - 1] if t else 0, even=lambda t, v: even[t], odd=lambda t, v: odd[t])
    got = {c.at: c for c in f.follow(a, values, 1000)}
    assert set(got) == {1000 + at[n] for n in ('code', 'raw', 'even', 'odd')}
    assert got[1000 + at['code']].codes == {0: 1, 1: 6, 2: 11} and got[1000 + at['code']].late == 0
    assert got[1000 + at['raw']].codes == {0: 0, 1: 0, 2: 1}                       # says only a part of it, as RAW yes or no
    assert got[1000 + at['even']].late > 0

def test_two_values():
    """A bank number that goes to and fro must not be taken for a switch with two values."""
    values = f.order(2, 4)
    a, at = pictures(values, switch=lambda t, v: v, bank=lambda t, v: t % 2, other_bank=lambda t, v: t // 2 % 2)
    assert [c.at for c in f.follow(a, values, 0)] == [at['switch']]

def test_groups_name_copies_and_turns():
    values = f.order(3, 6)
    even, odd = by_turns(values, 0), by_turns(values, 1)
    a, at = pictures(values, code=lambda t, v: v + 1, even=lambda t, v: even[t], odd=lambda t, v: odd[t], other=lambda t, v: v != 1)
    g = f.groups(f.follow(a, values, 0))
    same = next(x for x in g if x[0].codes == {0: 1, 1: 2, 2: 3})
    assert [c.at for c in same] == [at['code'], at['even'], at['odd']] and len(g) == 2
    assert f.turns(same) == [(at['even'], at['odd'])]                               # at each time one of the two is right

def test_steps():
    assert f.steps('menu down:200 wait:500 switch:S pin:6.4 half photo') == [('key', 'menu'), ('key', 'down', 200), ('wait', 500), ('switch', 'S'), ('pin', 6, 4), ('half',), ('photo',)]
    for bad in 'meny', 'switch:X', 'wait':
        try:
            f.steps(bad)
        except ValueError:
            continue
        assert False, bad

def test_other_ways_through_the_menu():
    """The menu keeps the place of its cursor, so the second time fewer steps lead there."""
    assert f.ways('menu left right down right')[:2] == ['menu left right down right', 'menu left right right'] and 'menu left' not in f.ways('menu left right down right')
