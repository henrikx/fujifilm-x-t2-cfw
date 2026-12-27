#!/usr/bin/env python3
"""The dearest frames of the follower with our code (ultratrack/follow/) and without, in million instructions (docs/port.md): pictures on which its search finds
nothing that stands out, and doubt or loss forced on every frame; a subject that is not where it is expected while the picture moves (rule 13 of
our search 120 far and the original's in one frame); and the press. Memory waits are not counted.

  nice work/venv/bin/python ultratrack/sim/follow_cost.py [--kind neon] [--stock] [--radius N] [--jobs N] [--dearest]     radius: the original's search never wider than this
"""
import argparse, concurrent.futures, os, struct
import numpy as np
import chase, fast, follow_arm, session
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A

def texture(rng, size, colour=True, spread=45):
    a = rng.normal(0, 1, (480 // size + 1, 640 // size + 1, 3 if colour else 1))
    a = np.kron(a, np.ones((size, size, 1)))[:480, :640]
    return np.clip(np.array((120, 128, 128)) + a * ((spread, 14, 14) if colour else (spread,) + (0, 0)), 0, 255).astype(np.uint8)

def noisy(rng, base, spread):
    return np.clip(base + rng.normal(0, spread, base.shape), 0, 255).astype(np.uint8)

GREY = np.full((480, 640, 3), (120, 128, 128), np.uint8)
def moving(size, step=60, spread=45):
    """The same texture, `step` pixels further in every picture."""
    big = np.tile(texture(np.random.default_rng(1), size, spread=spread), (1, 2, 1))
    return lambda rng, k: noisy(rng, big[:, step * k % 640:][:, :640], 3)
PICTURES = {'new texture of 4 px': lambda rng, k: texture(rng, 4), 'new texture of 2 px': lambda rng, k: texture(rng, 2), 'new texture of 8 px': lambda rng, k: texture(rng, 8),
            'new texture of 16 px': lambda rng, k: texture(rng, 16), 'grey, noise 20': lambda rng, k: noisy(rng, GREY, 20), 'only noise': lambda rng, k: rng.integers(0, 256, (480, 640, 3)).astype(np.uint8),
            'weak texture of 4 px': lambda rng, k: texture(rng, 4, spread=12), 'moving texture of 4 px': moving(4), 'moving texture of 16 px': moving(16)}
FORCED = 'nothing', 'doubt', 'loss'
MOVED = {f'texture of {size} px, contrast {spread}, {step} px a frame': moving(size, step, spread) for size in (2, 4, 8, 16) for spread in (12, 45) for step in (24, 80)}
BESIDE = 'beside', 'beside after a poor match'
DEAREST = [('weak texture of 4 px', 'press')] + [(f'texture of {size} px, contrast 12, {step} px a frame', 'beside') for size in (4, 2) for step in (24, 80)]       # the same in ARM and in Thumb

def run(name, forced, kind='neon', stock=False, radius=None, frames=14, picture='3:2', rate=30):
    """[(all, of it ours, radius of the original's search or None)] per frame."""
    rng, wide = np.random.default_rng(7), []
    c = session.Camera(count=True, picture=picture) if stock else follow_arm.Camera(kind=kind, measure=True, count=True, picture=picture)
    def search(uc, *_):
        at = uc.reg_read(A.UC_ARM_REG_R5) + 1
        if radius is not None and c.read(at, 'B') > radius:
            c.write(at, 'B', radius)
        wide.append(c.read(at, 'B'))
    c.uc.hook_add(UC_HOOK_CODE, search, begin=0x189d920, end=0x189d920)
    out = []
    for k in range(frames):
        t = 3000 + k * 1000 // rate
        at = None if stock else c.sym['s']      # rescan_seen, pressed, matched, good, now, place, total, speed, ...
        if k > 2 and forced in BESIDE:
            c.uc.mem_write(at + 8, struct.pack('<2I', t - 1000 // rate, t - 1000 // rate))
            c.uc.mem_write(at + 20, struct.pack('<6i', (k * 97 % 400 + 120) * 256, (k * 61 % 200 + 140) * 256, 0, 0, 0, 0))
            c.write(at + 68, 'I', 0)
            c.write(at + 100, 'I', 0 if forced == 'beside' else 39000)
        elif not stock and k > 2 and forced != 'nothing':
            c.write(at + 12, 'I', t - 1000)
            if forced == 'loss':
                c.write(at + 8, 'I', t - 1000)
                c.write(at + 68, 'I', 1)
        wide.clear()
        r = c.live_frame(chase.Frame((PICTURES | MOVED)[name](rng, k), t))
        if k > 2 or forced == 'press':
            out.append((r.instructions / 1e6, 0 if stock else c.added[-1] / 1e6, wide[0] if wide else None))
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', default='neon'); ap.add_argument('--stock', action='store_true'); ap.add_argument('--radius', type=int); ap.add_argument('--picture', default='3:2')
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--dearest', action='store_true', help='only the press and the four dearest kinds of frames')
    a = ap.parse_args()
    cases = DEAREST if a.dearest else [(n, 'press') for n in PICTURES] + [(n, f) for n in PICTURES for f in (FORCED[:1] if a.stock else FORCED)] + [(n, f) for n in MOVED for f in BESIDE if not a.stock]
    worst = 0
    with concurrent.futures.ProcessPoolExecutor(a.jobs, initializer=fast.enable) as pool:
        for (name, forced), out in zip(cases, pool.map(run, *zip(*cases), *([v] * len(cases) for v in (a.kind, a.stock, a.radius, 14, a.picture)))):
            if forced == 'press':
                out = out[:3]
                print(f'{name}, the press and the two frames behind it: ' + ', '.join(f'{v[0]:.1f} (ours {v[1]:.1f})' for v in out), flush=True)
            else:
                m = max(out, key=lambda v: v[0])
                print(f'{name}, {forced}: most {m[0]:.1f}, ours in it {m[1]:.1f}, radius {m[2]}; median {np.median([v[0] for v in out]):.1f}, most of ours {max(v[1] for v in out):.1f}', flush=True)
            worst = max(worst, *(v[0] for v in out))
    print(f'worst {worst:.1f}')
