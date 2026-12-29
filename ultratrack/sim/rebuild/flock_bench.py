#!/usr/bin/env python3
"""Following birds that turn, flocks and swarms (flock.py): who stays on the right bird, and how it is lost.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/flock_bench.py [turns flock swarm bird:turns:45:0.2+press ...] [--who ultra,stock,movement] [--first 0] [--seeds 4] [--jobs 3] [--each]

Per case, over all frames in which the bird is well inside the picture and to be seen: % on the right bird, on its wing (too far from the body for score.py), waiting (says that it isn't seen), on another bird, on the sky; runs never
lost for more than 200 ms; when the others were first lost (ms, median); how many of them came back; how they were lost (waiting/another bird/sky); the largest and usual instructions
(millions; as counted by cost.py for ultra, really for the original).
"""
import argparse, collections, os, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import flock, seeds

SETS = dict(turns=[f'bird:turns:{v}:{k}' for v in (13, 25, 45, 105) for k in (.2, .5)], flock=[f'bird:flock:{v}:{k}' for v in (25, 45) for k in (.2, .5)],
            swarm=[f'bird:swarm:11:{k}' for k in (.2, .5)])
SETS |= {k + 'press': [c + '+press' for c in v] for k, v in SETS.items()}

def job(a):
    """The marks of one run, and its instructions per frame."""
    who, case, number = a
    import anchor, bench, ultra
    ultra.WHO = who
    try:
        if who == 'ultra':
            sc, rs = ultra.run(case, number)
        else:
            plain, _, press = case.partition('+')
            frames, start, band = ultra.pictures(plain, number)
            f = frames[0]
            sc = dict(truth=[(f.time, f.x, f.y, f.size, f.visible) for f in frames])
            if press:
                start = np.add(start, bench.press_beside(number))
            rs = bench.follow(who, frames, tuple(map(int, start)))
    finally:
        ultra.WHO = 'ultra'
    if who == 'ultra':
        rs = [(r.x, r.y, r.state == anchor.LOCKED, r.instructions) for r in rs]
    return who, case, number, sc, rs

def judged(a):
    who, case, number, sc, rs = job(a)
    import ultra
    plain = case.partition('+')[0]
    (_, kind, span, shake), seed = plain.split(':'), seeds.case_seed(plain, number)
    if who == 'ultra':                  # there the truth is where the press was on the bird; here the body counts
        w = flock.World(seed, kind, int(span), float(shake))
        truth = [(t, *w.where(0, t)[:2], size, seen) for t, _, _, size, seen in sc['truth']]
    else:
        truth = sc['truth']
    o = flock.others(seed, kind, int(span), float(shake), [t[0] for t in truth])
    return who, case, number, flock.marks(truth[1:], [(x, y, f == 1) for x, y, f, _ in rs][1:], o[1:]), [r[3] / 1e6 for r in rs[1:]]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cases', nargs='*', default=['turns', 'flock', 'swarm'])
    ap.add_argument('--who', default='ultra')
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--seeds', type=int, default=4)
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--each', action='store_true')
    a = ap.parse_args()
    a.cases = a.cases or ['turns', 'flock', 'swarm']
    jobs = [(w, c, a.first + n) for w in a.who.split(',') for x in a.cases for c in SETS.get(x, [x]) for n in range(a.seeds)]
    got = collections.defaultdict(list)
    print(f'{"":34} runs |   on  edge  wait other   sky | kept  lost at  back  lost as wait/other/sky | instructions')
    def line(label, ms):
        k = collections.Counter(m['how'] for m, _ in ms)
        lost = [m['until'] for m, _ in ms if m['until'] is not None]
        ops = np.concatenate([o for _, o in ms])
        print(f'{label:34} {len(ms):4} |' + ''.join(f'{100 * np.mean([m[x] for m, _ in ms]):6.1f}' for x in ('on', 'edge', 'wait', 'other', 'sky')) +
              f' | {len(ms) - len(lost):4} {np.median(lost) if lost else 0:8.0f} {sum(m["back"] for m, _ in ms):5} {k["wait"]:8}/{k["other"]}/{k["sky"]}'
              f'          | {np.median(ops):5.1f} {ops.max():5.1f}', flush=True)
    with Pool(a.jobs) as pool:
        for w, c, n, m, ops in pool.imap(judged, jobs):
            got[w, c].append((m, ops))
            if a.each:
                line(f'  {w} {c} {n}', [(m, ops)])
            if len(got[w, c]) == a.seeds:
                line(f'{w} {c}', got[w, c])
    for w in a.who.split(','):
        for x in a.cases:
            if x in SETS:
                line(f'= {w} {x}', [m for c in SETS[x] for m in got[w, c]])

if __name__ == '__main__':
    main()
