#!/usr/bin/env python3
"""The improved Wide/Tracking as ARM code (ultratrack/sim/follow_arm.py) against the prototype it was made from, over the quick set of ultratrack/sim/versus.py.

  nice work/venv/bin/python ultratrack/sim/follow_bench.py run FILE [--only GROUP] [--versions python,arm] [--jobs 3]
  ... table FILE              frames that are the same, and what becomes of the runs, by the marks of versus.py

python    ultratrack/sim/guard.py with the parts that are ported, on 4:2:2 pictures
arm       the ARM code as it is built for the card, with NEON
plain     the same without NEON
Both follow only, with the scene's distances of the points; no choice of focus points runs behind them (ultratrack/tests/test_wait_arm.py compares that).
"""
import argparse, collections, json, multiprocessing, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, 'rebuild'), HERE, os.path.join(HERE, '..', 'scene')]
import struct
import numpy as np

def follow(version, frames, part):
    """[(x, y, found, score, sure)] per frame."""
    import bench, chase, follow_arm, guard_bench, session
    import point_choice as pc
    make = {'stock': session.Camera, 'python': follow_arm.ReferenceCamera, 'plain': follow_arm.Camera, 'arm': follow_arm.Camera}[version]
    kw = {} if version in ('stock', 'python') else dict(kind='neon' if version == 'arm' else 'plain')
    picture = part['picture']
    drawn = '4:3' if picture == '16:9' and part['how'] == 'exact' else picture              # its black rows are in the frames, as in bench.Camera
    if part['how'] == 'exact':
        c = type('Exact', (bench.ExactStart, make), {})(part['start'], drawn, **kw)
    else:
        c = make(part['point'], picture=drawn, **kw)
    if drawn != picture:
        c.uc.mem_write(session.ASPECT, struct.pack('<HH', *chase.SHAPES[picture]))
        if version == 'python':
            c.prototype.fixed_band = chase.BANDS[picture]
    out, scan, measured, readings = [], part.get('scan'), None, part['readings']
    if part['how'] == 'exact' and readings:
        readings = readings.get('guard')
    g = c.prototype if version == 'python' else c
    for k, f in enumerate(frames):
        if scan and part['times'][k] >= scan:
            scan = None
            c.new_start(part['point'])
        t = part['times'][k] if 'times' in part else f.time
        if readings and version != 'stock' and (measured is None or t - measured >= guard_bench.EVERY - 5):         # as guard_bench.Loop.frame
            measured, points, window = t, readings[t], pc.window(c.focus_point)
            g.measured(t, {p: v for p, v in points.items() if session.in_window(window, p)})
        r = c.live_frame(f)
        found = not (r.lost if version == 'stock' else c.prototype.missed if version == 'python' else c.missed) and c.following
        out.append((r.x, r.y, int(found), r.score, int(c.prototype.sure_of_it if version == 'python' else version != 'stock' and c.sure)))
    return out

def one(job):
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    import run_worker, versus
    k, group, spec, versions = job
    kind, model, args = spec
    import guard_bench as gb
    own = gb.run, gb.judge
    images, info = run_worker.make(spec)            # puts its own in their place
    gb.run, gb.judge = own
    rows = []
    if images is not None:
        import chase
        frames = [chase.Frame(np.asarray(i), *m) for i, m in zip(images, info['frames'])]
        for n, part in enumerate(info['parts']):
            runs = {v: follow(v, frames, part) for v in versions}
            marks = {}
            for v, r in runs.items():
                run = [(x, y, f, None) for x, y, f, *_ in r]
                if part['how'] != 'exact':
                    run = [(x, y, bool(f), None) for x, y, f, *_ in r]
                m = versus.marks(info, part, run)
                marks[v] = m and {a: b for a, b in vars(m).items() if isinstance(b, (int, float, str, bool, type(None)))}
            rows.append(dict(scene=k, part=n, group=group, label=part['label'], times=[m[0] for m in info['frames']], runs=runs, marks=marks))
    return k, info['skipped'], rows

def run(a):
    import fast, versus
    scenes = [(k, c.group, c.spec, a.versions.split(',')) for k, c in enumerate(versus.quick()) if not a.only or c.group in a.only.split(',')]
    done = set()
    if os.path.exists(a.file):
        done = {json.loads(l)['scene'] for l in open(a.file)}
    with multiprocessing.get_context('spawn').Pool(a.jobs, fast.enable, maxtasksperchild=8) as pool, open(a.file, 'a') as f:
        for k, skipped, rows in pool.imap_unordered(one, [s for s in scenes if s[0] not in done]):
            for r in rows or [dict(scene=k, skipped=skipped)]:
                f.write(json.dumps(r) + '\n')
            f.flush()

def table(a):
    rows = [r for r in map(json.loads, open(a.file)) if 'runs' in r]
    for v in ('plain', 'arm'):
        n = collections.Counter()
        for r in rows:
            p, q = (r['runs'].get(k) for k in ('python', v))
            if not p or not q:
                continue
            n['runs'] += 1
            n['equal runs'] += p == q
            first = next((k for k, (x, y) in enumerate(zip(p, q)) if x != y), None)
            for x, y in zip(p, q):
                n['frames'] += 1
                n['place'] += x[:2] == y[:2]
                n['score'] += x[3] == y[3]
                n['state'] += x[2] == y[2] and x[4] == y[4]
            if first is not None:
                off = [max(abs(x[0] - y[0]), abs(x[1] - y[1])) for x, y in zip(p, q)]
                print(f'  {v} {r["scene"]}.{r["part"]} {r["group"]}, {r["label"]}: from frame {first} of {len(p)}, {sum(o > 0 for o in off)} other places, furthest {max(off)}; marks {short(r["marks"]["python"])} / {short(r["marks"][v])}')
        print(v, dict(n))
    print('\n| group | runs | ' + ' | '.join(versions := list(rows[0]['runs'])) + ' |')
    for g in dict.fromkeys(r['group'] for r in rows):
        of = [r for r in rows if r['group'] == g]
        print(f'| {g} | {len(of)} | ' + ' | '.join(total([r['marks'][v] for r in of]) for v in versions) + ' |')
    print(f'| all | {len(rows)} | ' + ' | '.join(total([r['marks'][v] for r in rows]) for v in versions) + ' |')

def short(m):
    return m and m['outcome']

def total(marks):
    """On the subject all the time, or again at the end / off it at the end / of runs that can be judged."""
    n = collections.Counter(m['outcome'] for m in marks if m)
    return ', '.join(f'{k} {v}' for k, v in sorted(n.items()))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('what', choices=('run', 'table'))
    ap.add_argument('file')
    ap.add_argument('--only')
    ap.add_argument('--versions', default='python,arm')
    ap.add_argument('--jobs', type=int, default=3)
    a = ap.parse_args()
    (run if a.what == 'run' else table)(a)
