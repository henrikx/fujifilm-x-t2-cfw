#!/usr/bin/env python3
"""UltraTrack against another follower on the scenes of ultra.py, run by run: where is it lost, and is the other lost there too?

  against.py run ultra|guard=new|stock DIR swing [case ...] [--first 3300] [--seeds 24] [--jobs 5]     every frame of every run, into DIR
  against.py lost DIR [DIR ...]                                                                        the lost runs of the first, and the others' there

guard gets the same modelled distances as in bench.py. What a lost run is (fault):
  near     beside the subject by at most NEAR pixels more than the mark allows, two frames at the most at a time, and on it at the end
  waiting  never on something else, but not seen for more than two frames in a row; on it at the end
  covered  the same, but only within ultra.BACK_AFTER after a cover
  off      on something else for a while, on the subject at the end          lost     not on it at the end
"""
import argparse, collections, json, os, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
NEAR = 6
FAULTS = 'near', 'waiting', 'covered', 'off', 'lost'

def path(folder, case, number):
    return os.path.join(folder, f'{case.replace(":", "-")}_{number}.json')

def job(a):
    import bench, seeds, ultra
    who, folder, case, number = a
    if os.path.exists(path(folder, case, number)):
        return
    if who == 'ultra':
        sc, rs = ultra.run(case, number)
        run = dict(band=int(sc['band']), truth=np.asarray(sc['truth']).tolist(), out=[[r.x, r.y, int(r.state == 0), r.first, r.recent, r.instructions] for r in rs])
    else:
        plain = case.partition('+')[0]
        seed = seeds.case_seed(plain, number)
        got = bench.synthetic((case, seed, (who,)))[1]
        # bench.py marks the pressed place; beside the subject that is not what is meant
        truth = ultra.scene(plain, number)['truth'] if plain != case else got['truth']
        run = dict(band=got['band'], truth=np.asarray(truth, float).tolist(), out=[[float(x), float(y), int(f == 1)] for x, y, f, _ in got['out'][who]])
    os.makedirs(folder, exist_ok=True)
    with open(path(folder, case, number), 'w') as f:
        json.dump(run, f)

def seen(run):
    import score
    return [score.Seen(*map(float, t[:4]), bool(t[4]), (o[0], o[1]), o[2] == 1) for t, o in zip(run['truth'][1:], run['out'][1:])]

def fault(frames, band):
    """None for a run that is kept, else one of FAULTS."""
    import score, ultra
    try:
        m = score.score(frames, band)
    except ValueError:
        return None
    if m.outcome == 'kept':
        return None
    if m.outcome != 'back':
        return 'lost'
    over = [max(0., np.hypot(s.at[0] - s.x, s.at[1] - s.y) - min(score.LIMIT, s.size / 2)) if s.found else 0. for s in frames]
    longest = row = 0
    for o in over:
        row = row + 1 if o else 0
        longest = max(longest, row)
    if not m.wrong:
        return 'covered' if score.score(ultra.uncovered(frames), band).outcome == 'kept' else 'waiting'
    return 'near' if longest <= 2 and max(over) <= NEAR else 'off'

def load(folder):
    out = {}
    for f in sorted(os.listdir(folder)):
        case, _, number = f[:-5].rpartition('_')
        with open(os.path.join(folder, f)) as h:
            out[case, int(number)] = json.load(h)
    return out

def story(run):
    """Frame by frame, shortly: . on the subject, digits: tenths of the limit beside it beyond it (9: far), _ not seen, blank: outside."""
    import score
    out = ''
    for s in seen(run):
        e = np.hypot(s.at[0] - s.x, s.at[1] - s.y) - min(score.LIMIT, s.size / 2)
        inside = s.visible and score.EDGE <= s.x <= 640 - score.EDGE and run['band'] + 16 <= s.y <= 464 - run['band']
        out += ' ' if not inside and not s.found else '_' if not s.found else '.' if e <= 0 else str(min(9, int(e)))
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('run', 'lost'))
    ap.add_argument('rest', nargs='+')
    ap.add_argument('--first', type=int, default=3300)
    ap.add_argument('--seeds', type=int, default=24)
    ap.add_argument('--jobs', type=int, default=5)
    ap.add_argument('--brief', action='store_true')
    ap.add_argument('--only', nargs='*', help='these cases or sets')
    a = ap.parse_args()
    import ultra
    if a.what == 'run':
        who, folder, *cases = a.rest
        cases = [c for x in cases for c in ultra.SETS.get(x, [x])]
        import fast
        with Pool(a.jobs, fast.enable) as pool:
            for _ in pool.imap_unordered(job, [(who, folder, c, a.first + k) for k in range(a.seeds) for c in cases]):
                pass
        return
    only = {c.replace(':', '-') for x in a.only or () for c in ultra.SETS.get(x, [x])}
    runs = [{k: r for k, r in load(f).items() if not only or k[0] in only} for f in a.rest]
    faults = [{k: fault(seen(r), r['band']) for k, r in rs.items()} for rs in runs]
    for folder, fs in zip(a.rest, faults):
        n = collections.Counter(fs.values())
        print(f'{folder}: {n[None]} of {len(fs)} kept; ' + ', '.join(f'{f} {n[f]}' for f in FAULTS))
    print(collections.Counter(k[0] for k, f in faults[0].items() if f))
    if not a.brief:
        for k, f in faults[0].items():
            if f:
                print(f'{k[0]} {k[1]}: {f}   ' + ' | '.join(str(fs.get(k, "-")) for fs in faults[1:]))
                for rs in runs:
                    if k in rs:
                        print('   ', story(rs[k]))

if __name__ == '__main__':
    main()
