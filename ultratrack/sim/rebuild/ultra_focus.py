#!/usr/bin/env python3
"""UltraTrack with its own focus (anchor.py and focus.py) against the camera's, on the loop scenes of ultratrack/sim/versus.py: the same pictures,
readings (ultratrack/sim/readings.py) and marks (ultratrack/sim/score.py).

  nice work/venv/bin/python -I ultratrack/sim/rebuild/ultra_focus.py --first 900 [--seeds 2] [--model likely|hard] [--jobs 3] [--only comes,goes] [VERSION ...]

right %: of the time the subject is visible; soft: the longest time out of focus in one run, ms, mean and worst; error90: depths of field;
jumps per second. "Right" is within 3 depths of field for the camera's (guard_bench.RIGHT) and for ours. For the camera's versions the last
distance they took counts, without what their trend adds (ultratrack/sim/guard_bench.py); for ours, where the lens is sent.
The places UltraTrack finds are kept in work/ultra/ while anchor.py, blob.py and press.py stay the same, so work on focus.py is quick.
"""
import argparse, collections, hashlib, json, os, sys
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), 'scene')]
import guard_bench, seeds, versus
from ultra import STORE

def kept(key, k):
    """Where the places UltraTrack finds on this scene are kept."""
    code = hashlib.sha256(b''.join(open(os.path.join(HERE, f), 'rb').read() for f in ('anchor.py', 'blob.py', 'press.py'))).hexdigest()[:12]
    return os.path.join(STORE, f'focus-{key[:24]}-{k}-{code}.json')

def tracked(key, k, part):
    """[(x, y, seen)] of UltraTrack on a stored scene."""
    path = kept(key, k)
    if not os.path.exists(path):
        import run_cache, run_worker
        store = run_cache.Store()
        info = store.get('scenes', key)
        out = [r[:3] for r in run_worker.plain(run_worker.follow('rebuild', run_worker.load(store, key, info), part))]
        os.makedirs(STORE, exist_ok=True)
        with open(f'{path}.{os.getpid()}', 'w') as f:
            json.dump(out, f)
        os.replace(f'{path}.{os.getpid()}', path)
    with open(path) as f:
        return json.load(f)

def job(a):
    """The marks of UltraTrack with focus.py."""
    import focus, session
    key, k, info, part = a
    if part['picture'] not in ('3:2', '16:9', '4:3'):
        return None
    f, records = focus.Focus(), []
    readings = part['readings']
    for m, (x, y, seen), t in zip(info['frames'], tracked(key, k, part), part['times']):
        o = f.step(int(m[0]), readings[t], tuple(session.nearest_point(x, y)), seen, (int(x), int(y)))
        records.append((x, y, seen, (o.point, o.lens) if o else None))
    return versus.marks(info, part, records)

def table(rows, names):
    """rows: [(label, {name: Score})]."""
    print(f'{"":22}{"runs":>5}' + ''.join(f'{n[:30]:>34}' for n in names))
    print(f'{"":27}' + f'{"right %  soft worst err90 jumps":>34}' * len(names))
    by = collections.defaultdict(list)
    for label, m in rows:
        by[label].append(m)
        by['all'].append(m)
    for label, ms in sorted(by.items(), key=lambda x: x[0] == 'all'):
        line = f'{label:22}{len(ms):5}'
        for n in names:
            v = [m[n] for m in ms]
            f = lambda a, g=np.mean: g([x if x is not None else 0 for x in (getattr(s, a) for s in v)])
            line += f'{100 * f("right"):13.0f} {f("soft"):5.0f} {f("soft", max):5.0f} {f("error90"):5.1f} {f("jumps"):5.2f}'
        print(line)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('versions', nargs='*', metavar='VERSION')
    ap.add_argument('--first', type=int, required=True)
    ap.add_argument('--seeds', type=int, default=2)
    ap.add_argument('--model', default='likely')
    ap.add_argument('--only', default='')
    ap.add_argument('--jobs', type=int, default=3)
    a = ap.parse_args()
    c = versus.Comparison(a.versions or ['stock'], a.jobs)
    cases = [x for x in guard_bench.SCENES if x.startswith(tuple(a.only.split(',')))]
    scenes = [versus.scene(x.split(':')[0], 'scene', x, seeds.case_seed(x, a.first + s), model=a.model) for x in cases for s in range(a.seeds)]
    results, left = c.run(scenes)
    of = {(str(x.spec), label): m for x, label, m in results}
    jobs, at = [], []
    for x, key in c.keyed:
        info = key and c.store.get('scenes', key)
        for k, p in enumerate(info['parts'] if info else ()):
            if (str(x.spec), p['label']) in of:
                jobs.append((key, k, info, p))
                at.append((x.group, of[str(x.spec), p['label']]))
    with Pool(a.jobs) as pool:
        ours = []
        for i in range(0, len(jobs), versus.CHUNK):         # the store drops pictures used longest ago
            now = jobs[i:i + versus.CHUNK]
            gone = {key for key, k, _, _ in now if not os.path.exists(kept(key, k)) and not c.store.has_frames(key)}
            c._make([(x, key) for x, key in c.keyed if key in gone])
            ours += pool.map(job, now, 1)
    rows = [(g, {**m, 'UltraTrack': o}) for (g, m), o in zip(at, ours) if o]
    print(f'# seeds from {a.first}, readings: {a.model}; left out: {dict(left)}')
    table(rows, [v.name for v in c.versions] + ['UltraTrack'])
    for what, _, e in c.errors[:5]:
        print(f'ERROR in {what}: {e["error"]}')

if __name__ == '__main__':
    main()
