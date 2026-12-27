"""The closed loop: the original follower and its restart (ultratrack/sim/session.py), and the original choice of the focus point
(ultratrack/sim/point_choice.py), which decides where the follower restarts after a loss (0x17b0734, message 0x1657).

Original: follower, frame task, choice. Modelled: synthetic pictures, a flat subject and background, and which points
have a valid measurement (ultratrack/sim/cup.py). ASSUMED: one AF measurement for every second live-view frame.
"""
import dataclasses, sys
from multiprocessing import Pool
import numpy as np
import cup, prevent, session
import point_choice as pc
from cup import Hand

SIZE = 3.5                                      # subject, focus points

def shake(away, back, start=500, turn=80, seed=0):
    """A hand-held camera (ultratrack/scene/hand.py): tremor all the time, and an intended movement. Camera offset (px): from `start` ms turned aside by `away` within `turn` ms; back from `back` ms in 200 ms."""
    hand = Hand(f'loop {seed}')
    def f(t):
        out = np.clip((t - start) / turn, 0, 1) - (np.clip((t - back) / 200, 0, 1) if back else 0)
        yaw, pitch, _ = hand.tremor(t / 1000)
        return away * out + 17 * yaw, 17 * pitch
    return f

@dataclasses.dataclass
class Outcome:
    starts: list            # (ms, place) of every start of the follower
    follower: list          # place of the follower's point, per frame
    chosen: list            # place of the chosen point, per measurement
    def end(s):
        """Where the follower is in the last half second."""
        x = s.follower[-30:]
        return max(set(x), key=x.count)

def run(seed, camera, invalid=0.0, prevention=None, tuning=None, length=2500):
    world = session.World(seed, 'plain', camera, lambda t: (320, 240), size=int(SIZE * session.PITCH))
    choice = pc.Choice(tuning, prevent.make(prevention))
    rng, gaps = np.random.default_rng((seed, 1)), cup.Gaps(invalid, 10, np.random.default_rng((seed, 2)))
    out, state = Outcome([], [], []), {'n': 0, 'point': (6, 3), 'lost': False}
    def scene(t):
        x, y = world.where(t)
        return cup.Scene(SIZE, SIZE, ((x - 51.2) / session.PITCH, (y - 105.6) / session.PITCH))
    def report(cam, t):
        if state['n'] % 2 == 0:
            r = choice.step(int(1000 + t), scene(t).measure(0, rng, gaps.next()), cam.focus_point, lost=state['lost'])
            state['point'] = r.point
            out.chosen.append(cup.place(scene(t), r.point) if r.valid else 'none')
        state['n'] += 1
        return state['point']
    cam = session.Camera((6, 3), restart_point=report)
    for t in session.frame_times(length):
        r = cam.live_frame(world.frame(t))
        state['lost'] = bool(r.lost)
        out.follower.append('lost' if r.lost else cup.place(scene(t), cam.focus_point))
    out.starts = [(round(t), cup.place(scene(t), session.nearest_point(*p))) for t, p in cam.starts]
    return out

def _job(a):
    return run(a[0], shake(*a[1], seed=a[0]), *a[2:])

def sweep(rows, seeds=16, first_seed=200, processes=4):
    """rows: [(label, shake arguments, invalid, prevention, tuning)]"""
    jobs = [(first_seed + i, *r[1:]) for r in rows for i in range(seeds)]
    with Pool(processes) as pool:
        res = pool.map(_job, jobs, chunksize=1)
    print(f'{"":62}{"follower at the end":38}{"restarts on":32}choice at the end')
    for k, r in enumerate(rows):
        runs = res[k * seeds:(k + 1) * seeds]
        count = lambda x: ' '.join(f'{n} {w}' for w, n in sorted(((w, x.count(w)) for w in set(x)), key=lambda v: -v[1]))
        chosen = [max(set(o.chosen[-15:]), key=o.chosen[-15:].count) for o in runs]
        print(f'{r[0]:62}{count([o.end() for o in runs]):38}'
              f'{count([w for o in runs for _, w in o.starts[1:]]):32}{count(chosen)}', flush=True)

if __name__ == '__main__':
    turns = [('subject back before the restart', (300, 700)), ('subject back after the restart', (300, 1300)),
             ('turn of 2 points, not corrected', (90, None)), ('turn of 5 points, not corrected', (220, None))]
    sweep([(f'{l} | invalid {p:.0%} | {w or "stock"}', a, p, w, None)
           for l, a in turns for p in (0, .9) for w in (None, 'distance')])
