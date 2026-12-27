#!/usr/bin/env python3
"""How visible must the look before a search farther be? The scans are those of trial.py, evaluated by Fuji's code, with front() and falls() as in the camera; only the
look before them changes.

  looks.py FOLDER [DRAWS] [NAME ...]          a folder of trial.py with its trial-out-K.pickle and the points-*.npz it came from

way, needless: how far from the held place the lens goes at an ask without a reason, in depths, on average: the look's largest way, or 10 if a scan follows.
Frozen for fresh scenes (busy 9600-9619, far:2 and far:4 9600-9609), before any of them was drawn: "both ways, 1.25", the only one with a smaller way whose background is within 0 / 2 / 4 of 127 in both directions.
The look's noise is drawn DRAWS times for each ask, the scan's is the one that Fuji's code had. A picture lies half a step after the place where the lens was when it began."""
import collections, importlib.util, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import rules, scenes, short_search, trial
spec = importlib.util.spec_from_file_location('points_both_sides', os.path.join(HERE, 'both_sides.py'))      # there is another one in ultratrack/sim/
camera = importlib.util.module_from_spec(spec); spec.loader.exec_module(camera)

# places of the pictures in depths, + the way that the size says (both: + nearer); how far the lens goes against that way and with it; pictures
LOOKS = {'both ways, 2.5 (as built)': (True, (-2.5, 0, 2.5), 3.75, 3.75), 'both ways, 1.25': (True, (-1.25, 0, 1.25), 1.875, 1.875),
         'one way, 2.5': (False, (0, 2.5), 1.25, 3.75), 'one way, 1.25': (False, (0, 1.25), .625, 1.875),
         'one way from 0, 2.5': (False, (1.25, 3.75), 0, 5), 'one way from 0, 1.25': (False, (.625, 1.875), 0, 2.5)}

def pick(name, q, sums, full, z):
    """The way of the search, 0: none. z: the noise of the pictures, sigma 1."""
    both, places, _, _ = LOOKS[name]
    way = 1 if both else q['way']
    v = [int(max((sums[i, 0] * trial.curve(way * x, q['place'], q['w']) + sums[i, 1] * trial.curve(way * x, q['behind'], q['w'])) / full * (1 + q['noise'] * z[i]), 0) * 2 ** 20) for i, x in enumerate(places)]
    if both:
        return short_search.sharper_side(v)
    return way if v[1] - v[0] > v[0] // 10 else 0

def main():
    folder, draws = sys.argv[1], int((sys.argv[2:] or [20])[0])
    t = trial.load(folder)
    key = lambda q, way: (*(q[k] for k in ('case', 'seed', 'ask', 'noise', 'true')), way)
    at = {key(q, q['way']): q for q in t}
    end = {k: rules.right(q, camera.front(q, camera.fall)) for k, q in at.items() if q['sure']}
    files = {}
    count = {}
    for q in t:
        if not q['sure'] or (q['true'], q['way']) not in (('still', -1), ('still', 1), ('far', -1), ('near', 1)):
            continue
        name = scenes.named(folder, q['case'], q['seed'])
        if name not in files:
            files[name] = np.load(name)['sums']
        sums = files[name][q['ask']]
        full, own = max(np.quantile(sums[:, 0] + sums[:, 1], .9), 1), sums[:, :, q['own']]
        zs = np.random.default_rng((q['seed'], q['ask'], 83, *map(ord, q['case'] + q['true']), round(100 * q['noise']))).normal(0, 1, (draws, 3))
        for look in sys.argv[3:] or LOOKS:
            if LOOKS[look][0] and (q['true'], q['way']) == ('still', 1):
                continue
            c = count.setdefault((look, q['noise'], q['true'], q['way']), collections.Counter())
            for z in zs:
                w = pick(look, q, own, full, z)
                c[end[key(q, w)] if w else int(q['true'] == 'still'), q['turn'] > 25] += 1
                c['go'] += w != 0
            c['n', q['turn'] > 25] += 1
    f = lambda c, r, b: f'{c[r, b] / draws:.1f}'
    print(f'{len(t)} searches, {draws} draws of each look\n| look | noise | not moved, of 127 or so: background, asked farther / nearer | sent on | way, needless | farther: found a, b; wrong a, b | nearer: found a, b; wrong a, b |\n|---|---|---|---|---|---|---|')
    for look in sys.argv[3:] or LOOKS:
        for n in trial.NOISES:
            s = [count[look, n, 'still', w] for w in (-1, 1) if (look, n, 'still', w) in count]
            line = f'| {look} | {n:.0%} | ' + ' / '.join(f'{(c[-1, False] + c[-1, True]) / draws:.1f}' for c in s) + f" of {s[0]['n', False] + s[0]['n', True]} | " + ' / '.join(f"{c['go'] / draws:.0f}" for c in s)
            line += ' | ' + ' / '.join(f"{(10 * c['go'] + max(LOOKS[look][2:]) * (draws * (c['n', False] + c['n', True]) - c['go'])) / draws / (c['n', False] + c['n', True]):.1f}" for c in s)
            for a in ('far', -1), ('near', 1):
                c = count[(look, n, *a)]
                line += f" | {f(c, 1, False)}, {f(c, 1, True)}; {f(c, -1, False)}, {f(c, -1, True)} of {c['n', False]}, {c['n', True]}"
            print(line + ' |')

if __name__ == '__main__':
    main()
