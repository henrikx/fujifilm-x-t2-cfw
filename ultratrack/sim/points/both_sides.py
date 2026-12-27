#!/usr/bin/env python3
"""The table "a look to both sides first" once more, with the whole numbers of the camera's code (sharper_side() and front() of ultratrack/sim/short_search.py, which ultratrack/tests/test_both_ways.py holds against the ARM code) instead of rules.py: `before` is front() as in the study, `camera` also wants the place to be seen to fall on both sides.

  both_sides.py FOLDER            a folder of trial.py with its trial-out-K.pickle"""
import collections, os, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import rules, trial, short_search

DEPTH, FOCAL = 64, 350                          # places of the lens in a depth of field, 1/10 mm
WAY = .16 * 974 / 44.8 * 14 * FOCAL / 6         # of the lens from infinity to 1 m, so that half a subject is as wide as in rules.beside()

def side(q):
    return short_search.sharper_side([max(int(v * 2 ** 20), 0) for v in q['look']])

def fall(q):
    """Of each point, from the pictures as ultratrack/emulator/block_scans.py gave them."""
    at = q['o']['at']
    return [short_search.falls([int(q['values'][min(int(abs(x) / 2.5), 4)][k] * 2 ** 20) for x in at], [round(x * DEPTH) for x in at], DEPTH) for k in range(25)]

def front(q, fall=None):
    p = short_search.front([(kind, round(place * DEPTH)) for kind, place in q['o']['points']], q['own'], DEPTH, 6 * round(WAY / q['d0']) / (14 * FOCAL), fall and fall(q))
    return None if p is None else p / DEPTH

if __name__ == '__main__':
    t, limits = trial.load(sys.argv[1]), rules.Limits()
    key = lambda q, way: (*(q[k] for k in ('case', 'seed', 'ask', 'noise', 'true')), way)
    at = {key(q, q['way']): q for q in t}
    ways = {'study': (lambda q: rules.side(q, limits), lambda q: rules.front(q, q['o'], limits)), 'before': (side, front), 'camera': (side, lambda q: front(q, fall))}
    done = {name: {} for name in ways}
    for name, (which, rule) in ways.items():
        for n in trial.NOISES:
            line = f'{name:6} {n:4.0%}'
            for true, first in ('still', -1), ('far', -1), ('near', 1):
                count = collections.Counter()
                for q in t:
                    if (q['true'], q['way'], q['noise'], q['sure']) == (true, first, n, True):
                        go = at.get(key(q, which(q)))
                        r = done[name][key(q, 0)] = rules.right(q, rule(go)) if go else int(true == 'still')
                        count[r, q['turn'] > 25] += 1; count['all'] += 1
                line += f' | {true}: found {count[1, False]}, {count[1, True]}; wrong {count[-1, False]}, {count[-1, True]} of {count["all"]}'
            print(line)
    print(sum(done['study'][k] != done['before'][k] for k in done['study']), 'of', len(done['study']), 'come out differently before;',
          sum(rules.side(q, limits) != side(q) for q in t), 'of', len(t), 'looks')
