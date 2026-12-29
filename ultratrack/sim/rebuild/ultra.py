#!/usr/bin/env python3
"""Quick runs of UltraTrack (anchor.py) alone, on scenes that are made once and kept in work/ultra/. For work on the tracker; comparisons
with the camera's own go through ultratrack/sim/versus.py and ultra_versus.py, with the same scenes and marks.

  nice work/venv/bin/python -I ultratrack/sim/rebuild/ultra.py [birds] [walk] [rest] [bird:clear:25:0.5 ...] [--seeds 3] [--first 0] [--each] [--jobs 3]

COLOUR=full before it gives every pixel its own colour; otherwise two pixels share theirs, as in the camera.
WHO=stock before it runs the camera's own tracking on the same scenes, WHO=movement the combined fix.

Per case: runs kept, kept or back at the end, ends elsewhere (slip, drift); frames right, reported wrong and waited, in %; the box's jitter;
instructions as the tracker counts them, usual and worst (thousands).
"""
import argparse, collections, os, sys, types
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
SQUARE = '--square' in sys.argv
WHO = os.environ.get('WHO', 'ultra')      # stock, movement: another follower of ultratrack/sim/rebuild/bench.py on the same scenes
STORE = os.path.join(HERE, '..', '..', '..', 'work', 'ultra')
STORE_BIRDS = os.path.join(os.path.dirname(STORE), 'birds', 'scenes')        # flock.py: longer and larger

BIRDS = ([f'bird:clear:{v}:{n}' for v in (12, 16, 25, 35, 50) for n in (.5, 2, 4)] + ['bird:clear:90', 'bird:clear:215'] +
         [f'bird:{k}:{v}' for k in ('cloud', 'blue', 'trees', 'branch', 'side', 'start', 'tones') for v in (16, 25, 35, 50, 90)])
WALK = [f'smallwalk:{k}:{v}' for k in ('plain', 'hard') for v in (16, 24, 40)] + [f'dullwalk:{k}:3{r}' for k in ('plain', 'hard') for r in ('', '@60')] + [
        'walkhidden:plain:800', 'walkhidden:hard:800', 'panwalk:hard:25', 'flat:plain:10', 'runner:hard:20', 'runner:hard:50', 'runner:hard:90', 'runner:hard:50@60']
REST = ['turn:hard:120', 'turn:hard:200', 'turn:plain:120', 'reversal:hard:80', 'lookalike:plain:20', 'lookalike:hard:60', 'hidden:hard:300', 'hidden:hard:800',
        'crossing:hard:15', 'small:hard:16', 'small:hard:24', 'small:hard:40', 'dull:hard:60', 'gaps:hard:60', 'leaves:hard:20', 'returns:hard:20',
        'grows:hard:1.8', 'morphs:hard:1000', 'same:0', 'nodetail:0', 'covered:95']
# The groups. +press: pressed on a focus point up to half their distance beside the subject, as with the camera
SWING = ['turn:hard:120', 'turn:hard:200', 'turn:plain:120', 'reversal:hard:80', 'small:hard:16', 'small:hard:24', 'small:hard:40', 'dull:hard:60', 'gaps:hard:60',
         'same:0', 'nodetail:0', 'turn:hard:200@60']
MOVING = ([f'runner:hard:{v}' for v in ('20', '50', '90', '50@60', '90@60')] + ['panwalk:hard:25', 'dullwalk:plain:3', 'dullwalk:hard:3', 'walkhidden:plain:800',
          'walkhidden:hard:800', 'flat:plain:10'] + [f'smallwalk:{k}:{v}' for k in ('plain', 'hard') for v in (16, 24, 40)])
SMALL = [f'small:hard:{v}' for v in (16, 24, 40)] + [f'smallwalk:{k}:{v}' for k in ('plain', 'hard') for v in (16, 24, 40)]
SKY = [f'bird:clear:{v}:{n}' for v in (12, 16, 25, 35, 60) for n in (.5, 4)] + [f'bird:{k}:{v}' for k in ('cloud', 'blue', 'side', 'tones') for v in (16, 25, 45)]
LEAVES = [f'bird:{k}:{v}' for k in ('trees', 'branch', 'start') for v in (16, 25, 45)]
OTHER = ['lookalike:plain:20', 'lookalike:hard:60', 'hidden:hard:300', 'hidden:hard:800', 'crossing:hard:15', 'leaves:hard:20', 'returns:hard:20', 'grows:hard:1.8',
         'morphs:hard:1000', 'covered:95', 'bird:clear:90', 'bird:clear:215', 'bird:trees:90', 'bird:cloud:90']
PAIR = [f'bird:{k}:{v}' for k in ('pair', 'cross') for v in (16, 25, 45)]
beside = lambda cases: [c + '+press' for c in cases]
SETS = dict(birds=BIRDS, walk=WALK, rest=REST, swing=SWING, moving=MOVING, small=SMALL, sky=SKY, leaves=LEAVES, other=OTHER, pair=PAIR, pairpress=beside(PAIR),
            skypress=beside(SKY), leavespress=beside(LEAVES), smallpress=beside(SMALL))

import photos
for _name, _which in ('photos', photos.FIRST), ('photos2', photos.SECOND), ('photos3', photos.THIRD):
    SETS[_name] = photos.cases(_which)
    SETS[_name + 'press'] = beside(SETS[_name])

def pictures(case, number):
    """(frames, start, band) of a case, as ultratrack/sim/rebuild/bench.py draws it."""
    import bench, seeds
    trace, bench.trace = bench.trace, lambda who, frames, start, picture, readings: (frames, start, bench.BANDS[picture])
    try:
        return bench.synthetic((case, seeds.case_seed(case, number), ()))[1]
    finally:
        bench.trace = trace         # against.py runs a follower with it afterwards

def scene(case, number):
    """{levels, truth, start, band} of a case."""
    import flock
    folder = STORE_BIRDS if case.split(':')[1:2] and case.split(':')[1] in flock.KINDS else STORE
    path = os.path.join(folder, f'{case.replace(":", "-")}-{number}.npz')
    if not os.path.exists(path):
        import anchor
        frames, start, band = pictures(case, number)
        first = frames[0]
        ox, oy = (start[0] - first.x) / first.size, (start[1] - first.y) / first.size
        pyramids = [anchor.Pyramid(f.image, band).level for f in frames]
        os.makedirs(folder, exist_ok=True)
        part = f'{path}.{os.getpid()}.npz'
        np.savez(part, start=start, band=band, truth=[[f.time, f.x + ox * f.size, f.y + oy * f.size, f.size, f.visible] for f in frames],
                 **{str(w): np.array([p[w] for p in pyramids]).astype(np.uint8) for w in pyramids[0]})
        os.replace(part, path)
    return dict(np.load(path))

def levels(sc, k):
    """Frame k of a scene, reduced."""
    import anchor
    return anchor.Pyramid.of(anchor.simulated({int(w): sc[w][k] for w in sc if w.isdigit()}), int(sc['band']))

def run(case, number, **kw):
    """(truth, [Result])."""
    import anchor, bench
    case, _, press = case.partition('+')
    sc = scene(case, number)
    if press:
        sc['start'] = np.add(sc['start'], bench.press_beside(number))
    if WHO != 'ultra':
        frames, _, band = pictures(case, number)
        out = bench.follow(WHO, frames, tuple(map(int, sc['start'])), next(k for k, v in bench.BANDS.items() if v == band))
        return sc, [types.SimpleNamespace(x=x, y=y, state=anchor.LOCKED if f == 1 else anchor.SEARCHING, instructions=n) for x, y, f, n in out]
    t = anchor.Tracker(tuple(map(int, sc['start'])), band=int(sc['band']), **kw)
    return sc, [t.step(levels(sc, k), int(row[0])) for k, row in enumerate(sc['truth'])]

def square_marks(truth, places):
    """places: (x, y, seen) per frame. (steps while the subject stands still in the picture, [px]; how far it is behind in a swing, [px]; jumps; s).
    A step is how much the square moves against the subject from one frame to the next; a jump one of more than 8 pixels."""
    still, behind, jumps, spent, last = [], [], 0, 0, None
    for (t, x, y, _, visible), (u, v, seen) in zip(truth, places):
        now = (t, x, y, u - x, v - y) if visible and seen else None
        if now and last:
            dt = t - last[0]
            move, step = np.subtract(now[1:3], last[1:3]) * 33 / dt, np.hypot(*np.subtract(now[3:], last[3:]))
            speed, spent, jumps = np.hypot(*move), spent + dt / 1000, jumps + (step > 8)
            if speed < 4:
                still.append(step)
            if speed > 25:
                behind.append(-np.dot(now[3:], move) / speed)
        last = now
    return still, behind, jumps, spent

BACK_AFTER = 200            # ms after it can be seen again

def uncovered(seen):
    """Without the frames after a cover (or an absence) in which it is still waited for, if it is found within BACK_AFTER."""
    out, since, held = [], None, []
    for a, s in zip([None] + seen, seen):
        if s.visible and a and not a.visible:
            since = s.time
        if since is not None and s.visible and not s.found and s.time - since <= BACK_AFTER:
            held.append(s)
            continue
        if since is not None and (s.found or not s.visible):
            since, held = None, []                  # found in time: what was waited does not count
        elif held:
            out, since, held = out + held, None, []
        out.append(s)
    return out + held

def job(a):
    import anchor, score
    case, number = a
    sc, rs = run(case, number)
    seen = [score.Seen(*map(float, t[:4]), bool(t[4]), (r.x, r.y), r.state == anchor.LOCKED) for t, r in zip(sc['truth'][1:], rs[1:])]
    try:
        m = score.score(seen, int(sc['band']))
        m.fair = score.score(uncovered(seen), int(sc['band'])).outcome
    except ValueError:
        return case, number, None, None
    if SQUARE:
        return case, number, [square_marks(sc['truth'][1:], p) for p in ([(r.x, r.y, r.state == anchor.LOCKED) for r in rs[1:]],
                                                                        [(r.drawn.x, r.drawn.y, r.drawn.seen) for r in rs[1:]])], None
    return case, number, m, [r.instructions / 1000 for r in rs[1:]]

def squares(got, cases):
    print(f'{"":24} the place found: step still, 95 %; behind in a swing, 95 %, most; jumps a second | the same of the square, pixels')
    def line(label, ms):
        out = f'{label:24}'
        for k in (0, 1):
            still, behind, jumps, spent = (sum((m[k][i] for m in ms), type(ms[0][k][i])()) for i in range(4))
            q = lambda v, p: np.percentile(v, p) if len(v) else np.nan
            out += (f' {np.sqrt(np.mean(np.square(still))) if still else np.nan:6.2f} {q(still, 95):5.1f} {np.mean(behind) if behind else np.nan:6.1f} '
                    f'{q(behind, 95):6.1f} {q(behind, 100):6.1f} {jumps / max(spent, .1):5.2f} ' + '|' * (k == 0))
        print(out)
    for c in got:
        line(c, [m for _, m, _ in got[c]])
    for x in cases:
        if x in SETS:
            line('= ' + x, [m for c in SETS[x] for _, m, _ in got[c]])

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cases', nargs='*', default=['birds', 'walk'])
    ap.add_argument('--seeds', type=int, default=3)
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--each', action='store_true')
    ap.add_argument('--square', action='store_true', help='the drawn square instead: steps, how far behind, jumps')
    a = ap.parse_args()
    cases = [c for x in a.cases for c in SETS.get(x, [x])]
    got = collections.defaultdict(list)
    with Pool(a.jobs) as pool:
        for c, n, m, ops in pool.imap(job, [(c, a.first + k) for c in cases for k in range(a.seeds)]):
            if m:
                got[c].append((n, m, ops))
    if SQUARE:
        return squares(got, a.cases)
    print(f'{"":24} runs kept fair  end else  right wrong  wait jitter  usual  worst')
    def line(label, ms, each=a.each):
        n = len(ms)
        k = [m.outcome for _, m, _ in ms]
        mean = lambda f: 100 * sum(f(m) for _, m, _ in ms) / n
        ops = np.concatenate([o for *_, o in ms])
        print(f'{label:24} {n:4d} {k.count("kept"):4d} {sum(m.fair == "kept" for _, m, _ in ms):4d} {k.count("kept") + k.count("back"):4d} {k.count("slip") + k.count("drift"):4d}  '
              f'{mean(lambda m: 1 - m.lost - m.wrong):5.0f} {mean(lambda m: m.wrong):5.1f} {mean(lambda m: m.lost):5.0f} '
              f'{mean(lambda m: m.jitter or 0) / 100:6.2f} {np.median(ops):6.0f} {ops.max():6.0f}' + (' ' + ' '.join(f'{x}:{m.outcome}' for x, m, _ in ms if m.outcome != 'kept') if each else ''))
    for c in cases:
        if got[c]:
            line(c, got[c])
    for x in a.cases:
        if x in SETS:
            line('= ' + x, [m for c in SETS[x] for m in got[c]], False)

if __name__ == '__main__':
    main()
