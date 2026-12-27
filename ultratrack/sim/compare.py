#!/usr/bin/env python3
"""Compare stock tuning bytes with changed ones on the simulated subjects.

compare.py [--sensitivity 0..4] [--speed 0..2] [--obstacle SECONDS] [--seeds N] [--set ID=BYTE ...]

error: |tracker output - subject position one frame later|, in focus-position units (40 = one depth of field).
resisted: time the output stayed off the obstacle after it appeared. on obst.: time the output was on it.
reacq.: time from the obstacle leaving (or the subject changing) until the output is within one depth of field
of the subject and stays there. All of it rests on the assumptions in scenarios.py and tracker.py.
"""
import argparse, os, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenarios
from tracker import Tracker, DEPTH

WARMUP = 12         # frames left out of the error: the motion fit needs samples first
STAY = 3            # frames within tolerance that count as re-acquired

def run(scenario, overrides=None, sensitivity=2, speed=0):
    t = Tracker(overrides, sensitivity=sensitivity, speed=speed)
    return [t.step(f.time, f.measured, f.quality).position for f in scenario.frames]

def metrics(scenario, out, warmup=WARMUP, tol=DEPTH):
    fr, dt = scenario.frames, scenario.frames[1].time - scenario.frames[0].time
    err = sorted(abs(p - f.truth_next) for p, f in zip(out[warmup:], fr[warmup:]))
    m = dict(mean=statistics.fmean(err), p95=err[-(-95 * len(err) // 100) - 1],
             resisted_ms=None, on_obstacle_ms=None, reacquire_ms=None)
    start, end = scenario.start, scenario.end
    if start is None:
        return m
    on = [f.obstacle is not None and abs(p - f.obstacle) < abs(p - f.truth_next) for p, f in zip(out, fr)]
    if end > start:
        m['resisted_ms'] = dt * next((i for i, x in enumerate(on[start:end]) if x), end - start)
        m['on_obstacle_ms'] = dt * sum(on)
    good = [abs(p - f.truth_next) <= tol for p, f in zip(out, fr)]
    for i in range(end, len(fr) - STAY + 1):
        if all(good[i:i + STAY]):
            m['reacquire_ms'] = dt * (i - end)
            break
    return m

def average(results):
    """Mean over seeds; None (never re-acquired) if any seed has it."""
    return {k: None if any(r[k] is None for r in results) else statistics.fmean(r[k] for r in results)
            for k in results[0]}

def evaluate(overrides=None, sensitivity=2, speed=0, seeds=5, obstacle_s=scenarios.OBSTACLE_S):
    out = {}
    for name in scenarios.NAMES:
        sets = [scenarios.build(name, seed, obstacle_s) for seed in range(1, seeds + 1)]
        out[name] = average([metrics(s, run(s, overrides, sensitivity, speed)) for s in sets])
    return out

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--sensitivity', type=int, default=2, choices=range(5))
    ap.add_argument('--speed', type=int, default=0, choices=range(3))
    ap.add_argument('--obstacle', type=float, default=scenarios.OBSTACLE_S)
    ap.add_argument('--seeds', type=int, default=5)
    ap.add_argument('--set', action='append', default=[], metavar='ID=BYTE',
                    help='changed tuning byte, e.g. 0x50c0=200 (repeatable)')
    a = ap.parse_args(argv)
    changed = {int(i, 0): int(v, 0) for i, v in (x.split('=') for x in a.set)}
    sets = [('stock', None)] + ([('changed', changed)] if changed else [])
    res = {n: evaluate(o, a.sensitivity, a.speed, a.seeds, a.obstacle) for n, o in sets}
    print(f'sensitivity {a.sensitivity}, speed {a.speed}, obstacle {a.obstacle} s, {a.seeds} seeds, changed:',
          ' '.join(f'{i:#06x}={v}' for i, v in changed.items()) or '-')
    cols = ('mean', 'p95', 'resisted_ms', 'on_obstacle_ms', 'reacquire_ms')
    print(f'{"scenario":13} {"bytes":8} {"err mean":>8} {"err p95":>8} {"resisted":>8} {"on obst.":>8} {"reacq.":>8}')
    for name in scenarios.NAMES:
        for label, _ in sets:
            m = res[label][name]
            cells = ['never' if m[k] is None and k == 'reacquire_ms' and name in ('obstacle', 'switch')
                     else '-' if m[k] is None else f'{m[k]:.0f}' for k in cols]
            print(f'{name:13} {label:8} ' + ' '.join(f'{c:>8}' for c in cells))

if __name__ == '__main__':
    main()
