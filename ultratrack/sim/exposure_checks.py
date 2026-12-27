#!/usr/bin/env python3
"""Does bringing the references to the picture's brightness (ultratrack/sim/exposure_match.py) make the follower take wrong places?

  nice work/venv/bin/python -I ultratrack/sim/exposure_checks.py wrong --first 700 --seeds 10      lookalikes, a hidden subject, another one in its place
  nice work/venv/bin/python -I ultratrack/sim/exposure_checks.py hold --seconds 30                 does the measured brightness drift while nothing changes?
  nice work/venv/bin/python -I ultratrack/sim/exposure_checks.py cost                              instructions of the original, and what is added

The drawn, hand-held scenes of ultratrack/sim/guard_bench.py. The exposure rises or falls by a stop between 300 and 600 ms, on linear light through
ultratrack/scene/exposure.py's tone curve. What is white in the drawing stays white at most: these pictures hold nothing above it.
"""
import argparse, collections, dataclasses, multiprocessing, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'scene')]
import chase, exposure, exposure_bench, guard_bench, scene3d, score, session

CASES = 'lookalike:hard:60 hidden:hard:300 hidden:hard:1000 returns:hard:20 crossing:hard:15 replaced'.split()
CHANGES = {'held': 0., 'brighter': 1., 'darker': -1.}
VERSIONS = 'stock', 'movement', 'rows', 'matched'
STEPS = np.linspace(0, 1, 4096)
RGB = np.array([[1, 0, 1.402], [1, -.344136, -.714136], [1, 1.772, 0]])

def exposed(image, ev):
    """The same picture (Y, Cb, Cr) at another exposure."""
    if not ev:
        return image
    rgb = np.clip((image - (0., 128., 128.)) @ RGB.T / 255, 0, 1)
    out = exposure.develop(np.interp(rgb, exposure.tone(STEPS), STEPS), ev)
    return scene3d.ycc(255 * out)

def scene(case, seed, stops):
    """(frames, focus point, frame -> the pressed spot, time from which another subject stands there or None)"""
    swap = 600. if case == 'replaced' else None
    w, point, times = guard_bench.hand_scene('turn:hard:20' if swap else case, seed)
    frames = [w.frame(t) for t in times]
    if swap:
        other = guard_bench.hand_scene('turn:hard:20', seed + 1000)[0]
        w.fg, w.cache = other.fg, {}
        frames = [w.frame(t) if t >= swap else f for f, t in zip(frames, times)]
    ev = lambda t: stops * min(max((t - 300) / 300, 0), 1)
    frames = [dataclasses.replace(f, image=exposed(f.image, ev(t))) for f, t in zip(frames, times)]
    return frames, point, guard_bench.beside(session.point_xy(point), frames[0]), swap

def job(a):
    case, seed, change = a
    frames, point, spot, swap = scene(case, seed, CHANGES[change])
    out = {}
    for v in VERSIONS:
        c, seen = session.Camera(point, prototype=exposure_bench.VERSIONS[v](), picture='16:9'), []
        for f in frames:
            r = c.live_frame(f)
            x, y, visible = spot(f)
            seen.append(score.Seen(f.time, x, y, f.size, visible and not (swap and f.time >= swap), (r.x, r.y), not r.lost))
        after = [s.found for s in seen if swap and swap <= s.time < swap + 450]        # before the restart
        s = score.score(seen[1:], chase.BANDS['16:9'])
        out[v] = s.outcome, s.wrong, float(np.mean(after)) if after else None
    return case, change, out

def wrong(first, seeds, processes):
    rows = collections.OrderedDict()
    with multiprocessing.Pool(processes) as pool:
        for case, change, r in pool.imap(job, [(c, s, k) for c in CASES for k in CHANGES for s in range(first, first + seeds)]):
            rows.setdefault((case, change), []).append(r)
    print(f'seeds {first}..{first + seeds - 1}. per version: kept, on it at the end, % of frames wrong; replaced: % of frames in which the other subject is accepted')
    for (case, change), x in rows.items():
        cell = lambda v: (f'{100 * np.mean([r[v][2] for r in x]):4.0f} %' if case == 'replaced' else
                          f'{sum(r[v][0] == "kept" for r in x):3} {sum(r[v][0] in ("kept", "back") for r in x):3} {100 * np.mean([r[v][1] for r in x]):4.0f}')
        print(f'{case:20}{change:9}{len(x):3} ' + ' | '.join(f'{v} {cell(v)}' for v in VERSIONS))

def hold(seconds, seed=700):
    for kind in ('hard', 'plain'):
        path, _ = guard_bench.held(guard_bench.hand.Hand(seed))
        w = session.World(seed, kind, path, lambda t: (320, 240))
        m = exposure_bench.VERSIONS['matched']()
        c, level, lost, off = session.Camera(prototype=m, picture='16:9'), [], 0, []
        for t in np.arange(0, seconds * 1000, 1000 / 30):
            f = w.frame(t)
            w.cache = {}
            r = c.live_frame(f)
            level.append(m.level / m.first)
            lost += r.lost
            off.append(np.hypot(r.x - f.x, r.y - f.y))
        print(f'{kind}, {seconds} s held, constant light: level after each quarter', np.round(level[len(level) // 4 - 1::len(level) // 4], 3),
              'range', np.round((min(level), max(level)), 3), f'lost {lost} of {len(level)}, farthest {max(off):.0f} px')

def cost():
    w = session.World(700, 'hard', lambda t: (.1 * t, 0), lambda t: (320, 240))
    for v in ('stock', 'matched'):
        c = session.Camera(prototype=exposure_bench.VERSIONS[v](), picture='16:9', count=True)
        n = [c.live_frame(w.frame(t)).instructions for t in np.arange(0, 700, 1000 / 30)][2:]
        print(v, 'the original part, instructions per frame: median', int(np.median(n)), 'most', max(n))

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('wrong', 'hold', 'cost'))
    ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--seeds', type=int, default=6)
    ap.add_argument('--seconds', type=int, default=30)
    ap.add_argument('--processes', type=int, default=6)
    a = ap.parse_args()
    {'wrong': lambda: wrong(a.first, a.seeds, a.processes), 'hold': lambda: hold(a.seconds), 'cost': cost}[a.what]()
