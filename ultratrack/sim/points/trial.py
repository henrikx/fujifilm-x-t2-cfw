#!/usr/bin/env python3
"""The follower's own point against Fuji's pick, on the scenes of scenes.py, with Fuji's own evaluation in the emulator.

  trial.py make FOLDER PARTS CASE:FIRST-LAST ..     the searches: FOLDER/trial-in-K.pickle for ultratrack/emulator/block_scans.py, and FOLDER/trial.pickle with what is true in them
  trial.py table FOLDER                      from FOLDER/trial-out-K.pickle, with the rules and limits of rules.py

For each ask of scenes.py the lens stands at 0, and the subject is really there (still: a needless ask) or at -3 to -12 (farther) or 3 to 12 (nearer); what is behind it is 3 to 12 depths behind it.
A point's sum in a picture: (detail of the subject * curve about its place + the same for the rest) * (1 + noise). curve: .1 + .9 / (1 + (x / w)^2), w 2 to 8 depths, drawn for each ask."""
import os, pickle, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenes, rules

NOISES, X = (.05, .15, .30), 1.25 + 2.5 * np.arange(5)
CASES = ('still', -1), ('still', 1), ('far', -1), ('near', 1), ('far', 1), ('near', -1)          # what is true; which way is searched. The last two only for the look to both sides

def curve(x, at, w):
    return .1 + .9 / (1 + ((x - at) / w) ** 2)

def draw(folder, case, first, last):
    """[(ask, truth, way, noise, values, look)]; ask: the row of scenes.py; look: the own point at -2.5, 0, 2.5."""
    out = []
    for seed in range(first, last):
        z, s = np.load(scenes.named(folder, case, seed)), scenes.scene(case, seed)
        for n, (row, sums) in enumerate(zip(z['rows'], z['sums'])):
            rng = np.random.default_rng((seed, n, 81, *map(ord, case)))
            w, gap, m = rng.uniform(2, 8), rng.uniform(3, 12), rng.uniform(3, 12)
            if case.startswith('far'):
                m = float(np.clip(scenes.ss.sh.depths(row[6], row[7]), 3, 12))      # it really is so far away
            turn = scenes.turned(s, row[1])
            full = max(np.quantile(sums[:, 0] + sums[:, 1], .9), 1)
            for noise in NOISES if row[2] else (.15,):
                for true, way in CASES:
                    place = {'still': 0., 'far': -m, 'near': m}[true]
                    behind = min(place, 0) - gap
                    def value(i, x):
                        return (sums[i, 0] * curve(x, place, w) + sums[i, 1] * curve(x, behind, w)) / full * (1 + rng.normal(0, noise, 25))
                    values = [np.maximum(value(i, way * X[i]), 0).tolist() for i in range(5)]
                    own = int(row[8])
                    look = [float(value(i, x)[own]) for i, x in enumerate((-2.5, 0, 2.5))]
                    out.append(dict(case=case, turn=turn, seed=seed, ask=n, sure=bool(row[2]), beside=row[5], d=row[6], d0=row[7], own=own, head=row[9], share=float(sums[0, 2, own]), column=int((10 * row[3] - 288) // 448),
                                    true=true, way=way, place=place, behind=behind, w=w, noise=noise, values=values, look=look, size=rng.normal(0, 1), false=rng.uniform(.066, .15)))
    return out

def load(folder):
    with open(os.path.join(folder, 'trial.pickle'), 'rb') as f: t = pickle.load(f)
    parts = len([n for n in os.listdir(folder) if n.startswith('trial-in-')])
    for k in range(parts):
        with open(os.path.join(folder, f'trial-out-{k}.pickle'), 'rb') as f: out = pickle.load(f)
        for q, o in zip(t[k::parts], out):
            q['o'] = o
    return [q for q in t if q.get('o')]

def tables(t, limits):
    """x of n, and scenes in which it happened at least once."""
    def cell(g, f):
        k = sum(map(f, g))
        return f"{k} of {len(g)} ({k / max(len(g), 1):.0%})"
    def table(title, groups, f, names=rules.RULES):
        print(f'\n{title}\n| |', ' | '.join(f'{a}' for a in groups), '|\n|---|' + '---|' * len(groups))
        for name in names:
            print(f'| {name} |', ' | '.join(cell(g, lambda q: f(q, rules.RULES[name](q, q['o'], limits))) for g in groups.values()), '|')
    pick = lambda **k: [q for q in t if all(q[a] == b for a, b in k.items())]
    ways = {-1: 'farther', 1: 'nearer'}
    for way in ways:
        for sure in True, False:
            g = {f'noise {n:.0%}': pick(true='still', way=way, noise=n, sure=sure) for n in NOISES}
            g |= {f'{n:.0%}, turns': [q for q in g[f'noise {n:.0%}'] if q['turn'] > 25] for n in NOISES}
            table(f"**Not moved, searched {ways[way]}, tracker {'sure' if sure else 'not sure'}: background taken**", {a: b for a, b in g.items() if b}, lambda q, p: rules.right(q, p) < 0)
    calm = lambda q: q['turn'] <= 25
    for true, way in ('far', -1), ('near', 1):
        for what, f in ('found', lambda q, p: rules.right(q, p) > 0), ('wrong place', lambda q, p: rules.right(q, p) < 0):
            table(f'**Moved {ways[way]}, sure, does not turn: {what}**', {f'noise {n:.0%}': [q for q in pick(true=true, way=way, noise=n, sure=True) if calm(q)] for n in NOISES}, f)
        table(f'**Moved {ways[way]}, sure, turns: found**', {f'noise {n:.0%}': [q for q in pick(true=true, way=way, noise=n, sure=True) if not calm(q)] for n in NOISES}, lambda q, p: rules.right(q, p) > 0)
        g = [q for q in pick(true=true, way=way, noise=.15, sure=True) if calm(q)]
        for title, key, edges in ('depths moved', lambda q: abs(q['place']), (3, 5, 8, 10, 12.1)), ('distance, m', lambda q: q['d0'], (0, 1.5, 3, 6, 10)), ('head, pixels of 640', lambda q: q['head'], (0, 40, 70, 120, 999)):
            table(f'Found by {title}, noise 15 %', {f'{a} to {b}': [q for q in g if a <= key(q) < b] for a, b in zip(edges, edges[1:])}, lambda q, p: rules.right(q, p) > 0)
    # the look to both sides, then on that way with a rule
    at = {(q['case'], q['seed'], q['ask'], q['noise'], q['true'], q['way']): q for q in t}
    print('\n**A look to both sides first (own point at -2.5, 0, 2.5), then that way; "a, b": does not turn, turns**\n| rule | noise | not moved: background taken a, b | goes away: found a, b; wrong a, b | comes nearer: found a, b; wrong a, b |\n|---|---|---|---|---|')
    for name in 'own point', 'own, not where the background is', 'both', 'front', 'front, fits the size':
        for n in NOISES:
            line = f'| {name} | {n:.0%}'
            for true, first in ('still', -1), ('far', -1), ('near', 1):
                a, b = [], []
                for q in pick(true=true, way=first, noise=n, sure=True):
                    w = rules.side(q, limits)
                    go = at.get((*[q[k] for k in ('case', 'seed', 'ask', 'noise', 'true')], w))
                    (a if calm(q) else b).append(rules.right(q, rules.RULES[name](go, go['o'], limits)) if go else int(true == 'still'))
                line += ' | ' + ('' if true == 'still' else f'{a.count(1)}, {b.count(1)}; ') + f'{a.count(-1)}, {b.count(-1)} of {len(a)}, {len(b)}'
            print(line, '|')

if __name__ == '__main__':
    what, folder = sys.argv[1:3]
    if what == 'make':
        parts, t = int(sys.argv[3]), []
        for a in sys.argv[4:]:
            case, _, seeds = a.rpartition(':')
            t += draw(folder, case, *map(int, seeds.split('-')))
        with open(os.path.join(folder, 'trial.pickle'), 'wb') as f: pickle.dump(t, f)
        for k in range(parts):
            with open(os.path.join(folder, f'trial-in-{k}.pickle'), 'wb') as f: pickle.dump([(q['way'], q['values']) for q in t[k::parts]], f)
        print(len(t), 'searches', len({(q['case'], q['seed'], q['ask']) for q in t}), 'asks', len({(q['case'], q['seed']) for q in t}), 'scenes')
    else:
        t = load(folder)
        print(len(t), 'searches', len({(q['case'], q['seed'], q['ask']) for q in t}), 'asks', len({(q['case'], q['seed']) for q in t}), 'scenes;', rules.Limits())
        tables(t, rules.Limits())
