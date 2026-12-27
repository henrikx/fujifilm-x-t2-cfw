#!/usr/bin/env python3
"""Turns in which the live view's exposure follows the scene (ultratrack/scene/exposure.py), against the same turns with the exposure held.

  nice work/venv/bin/python -I ultratrack/sim/exposure_bench.py --first 700 --seeds 6 --save FILE [--versions stock,movement,..] [--cases bright,dark]

35 mm, hand-held with jolts (hand version 2), no translation; the cached stills hold linear light above white, so the highlights are
real there. Cases: `as is` the scene's own light; `bright`, `dark`: the part of the scene 8-14 degrees beside the subject and beyond has
STOPS more or less light, and the turn goes there. All start equally exposed. `held`: the exposure of the first frame stays.
`press`: it rises by a stop in the first 0.6 s whatever is seen, as the whole firmware does in the emulator after a half press.
Every version of a row gets the same frames. The truth is only used for the marks (ultratrack/sim/score.py).
"""
import argparse, collections, dataclasses, json, multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'scene')]
import chase, exposure, guard_bench, scene3d, score, session, turn, variants
import exposure_match

rc = scene3d.rc
LIGHTS = {'as is': 0., 'bright': 3., 'dark': -3.}
MODES = 'held', *exposure.SPEEDS, 'press'
PRESS = 1., 600.                        # stops, ms
TURNS = 60, 120, 240                    # deg/s
WHITE = 16.                             # the second set of frames is this much darker, so it holds what is above white in the first
VERSIONS = {'stock': lambda: None, 'movement': variants.Movement, **exposure_match.VERSIONS}
PICTURE = '16:9'

def angles(p):
    """Degrees to the right of the subject for each column of p's still (along its middle row)."""
    yaw, _, w, _ = rc.still_view(p)
    return np.degrees(np.arctan((np.arange(w) + .5 - w / 2) / (rc.focal_px(p.focal) * rc.OVERSAMPLE)) - yaw)

def parameters(subject, speed, fps, seed, diagonal=False):
    scene = 'outdoor' if subject else 'classroom'
    return rc.Params(scene, 35., None, float(speed), float(fps), 1 / 500 if subject else 1 / 150, 2.8, 0., diagonal, 0., 32, subject=subject, shake=1., seed=seed)

def linear(p, stops=0.):
    """(frames x rows x columns x 3 in linear light, without the bands; depth) of the turn. Blur is made from the light itself."""
    still = scene3d.load_still(p)
    rgb = np.asarray(still['rgb'], np.float32) * exposure.light(angles(p), stops)[None, :, None].astype(np.float32)
    down = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    low, depth = turn.make(p, still | {'rgb': rgb})
    high, _ = turn.make(p, still | {'rgb': rgb / WHITE})
    table = down(np.arange(256, dtype=np.float32) / 255).astype(np.float32)
    top = (rc.H - rc.PICTURE) // 2 if p.scene == 'outdoor' else 0
    cut = slice(top, rc.H - top)
    return [np.where(a[cut] >= 250, WHITE * table[b[cut]], table[a[cut]]) for a, b in zip(low, high)], depth

def develop(p, light, ev, first=0., noise=2., seed=0):
    """The frames of the follower: exposure first + ev[i], noise and colours as scene3d.as_frames."""
    rgb = np.zeros((len(light), rc.H, rc.W, 3), np.uint8)
    top = (rc.H - light[0].shape[0]) // 2
    for out, a, e in zip(rgb, light, ev):
        out[top:rc.H - top] = np.rint(255 * exposure.develop(a, first + e))
    return scene3d.as_frames(rgb, [rc.truth(p, i) for i in range(len(rgb))], p.scene == 'outdoor', noise, seed, 1, 0)

def exposures(p, light, usual, mode):
    """(exposure of the first frame, change in each frame), stops. usual: meter() of the scene's first frame without another light."""
    metered = [exposure.meter(a) for a in light]
    t = np.array([rc.frame_time(p, i) * 1000 for i in range(len(light))])
    ev = (np.zeros(len(t)) if mode == 'held' else PRESS[0] * np.clip((t - t[0]) / PRESS[1], 0, 1) if mode == 'press' else
          exposure.follow(t, metered, exposure.SPEEDS[mode]))
    return usual - metered[0], ev

def follow(version, point, frames, path, depth):
    c, seen = session.Camera(point, prototype=VERSIONS[version](), picture=PICTURE), []
    for f, d, (u, v, z) in zip(frames, depth, path):
        r = c.live_frame(f)
        near = d[int(v) - 4:int(v) + 5, int(u) - 4:int(u) + 5]
        seen.append(score.Seen(f.time, u, v, f.size, bool(np.nanmedian(near) > .9 * z), (r.x, r.y), not r.lost))
    return score.score(seen[1:], chase.BANDS[PICTURE])

def job(a):
    """[(case, mode, label, stops, {version: Score})]"""
    subject, speed, fps, seed, cases, modes, versions = a
    p = parameters(subject, speed, fps, seed)
    if not all(turn.covered(p, rc.frame_time(p, i + k)) for i in range(rc.n_frames(p)) for k in (-.5, 0, .5)):
        return []
    out, usual, starts = [], None, None
    for case in LIGHTS:
        if case not in cases and case != 'as is':
            continue
        light, depth = linear(p, LIGHTS[case])
        depth = depth if subject else np.nan_to_num(depth, nan=np.inf)
        usual = exposure.meter(light[0]) if usual is None else usual
        if case not in cases:
            continue
        for mode in modes:
            first, ev = exposures(p, light, usual, mode)
            frames = develop(p, light, ev, first, seed=seed)
            if starts is None:
                starts = guard_bench.start_points(p, frames, depth, range(len(frames)))
                starts = [starts[i] for i in np.random.default_rng((seed, 31, int(speed))).permutation(len(starts))[:2]]
            for kind, point, path in starts:
                out.append((case, mode, f'{subject or "classroom"} {speed} deg/s {fps}/s {kind}', float(ev[np.argmax(abs(ev))]),
                            {v: dataclasses.asdict(follow(v, point, frames, path, depth)) for v in versions}))
    return out

def show(rows, versions):
    table = collections.OrderedDict()
    for case, mode, label, ev, r in rows:
        table.setdefault((case, mode), []).append((ev, r, label))
    print('per version: kept, on the subject at the end; last: most exposure change, median and largest (stops)')
    for (case, mode), x in table.items():
        e = np.abs([ev for ev, *_ in x])
        kept = [sum(r[v]['outcome'] == 'kept' for _, r, _ in x) for v in versions]
        end = [sum(r[v]['outcome'] in ('kept', 'back') for _, r, _ in x) for v in versions]
        print(f'{case:7}{mode:8}{len(x):4} ' + ' | '.join(f'{v} {k:3} {n:3}' for v, k, n in zip(versions, kept, end)) + f' | {np.median(e):.1f} {e.max():.1f}')
    for v in versions[1:]:
        for base in dict.fromkeys(('stock', 'movement')):
            if base in versions and base != v:
                worse = [(c, m, l) for c, m, l, _, r in rows if r[base]['outcome'] == 'kept' and r[v]['outcome'] != 'kept']
                better = sum(r[v]['outcome'] == 'kept' and r[base]['outcome'] != 'kept' for *_, r in rows)
                print(f'{v}: kept and {base} not: {better}; {base} kept and {v} not: {len(worse)}', dict(collections.Counter(f'{c} {m} {l.split()[0]} {l.split()[1]}' for c, m, l in worse)))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--seeds', type=int, default=6)
    ap.add_argument('--versions', default=','.join(VERSIONS))
    ap.add_argument('--cases', default=','.join(LIGHTS))
    ap.add_argument('--modes', default=','.join(MODES))
    ap.add_argument('--rates', default='30,60')
    ap.add_argument('--save')
    ap.add_argument('--processes', type=int, default=6)
    a = ap.parse_args()
    split = lambda x: x.split(',')
    jobs = [(s, v, int(fps), h, split(a.cases), split(a.modes), split(a.versions)) for h in range(a.first, a.first + a.seeds) for s in ('flowers', 'fern', '')
            for v in TURNS for fps in split(a.rates)]
    jobs.sort(key=lambda j: j[0])           # so that a worker keeps its still
    rows, left = [], 0
    with multiprocessing.Pool(a.processes) as pool:
        for r in pool.imap(job, jobs):
            rows += r
            left += not r
    if a.save:
        with open(a.save, 'w') as f:
            json.dump(rows, f)
    print(f'seeds {a.first}..{a.first + a.seeds - 1}, {len(jobs)} turns, {left} left out (the hand leaves the still or no start point)')
    show(rows, split(a.versions))

if __name__ == '__main__':
    main()
