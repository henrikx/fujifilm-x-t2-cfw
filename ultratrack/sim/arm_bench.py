#!/usr/bin/env python3
"""Movement prediction as ARM code (ultratrack/sim/arm_movement.py) in the benchmark of ultratrack/sim/guard_bench.py, against stock and the Python version.

  nice work/venv/bin/python -I ultratrack/sim/arm_bench.py turns [--full] --first 500 --seeds 2 --save FILE     (arguments of guard_bench.py)
  arm_bench.py cost       instructions per live frame, original and added
"""
import multiprocessing, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import arm_movement, guard_bench, session

ARM = 'movement-arm'
VERSIONS = {v: guard_bench.VERSIONS[v] for v in ('stock', 'movement')} | {ARM: (ARM,)}
original = guard_bench.guard.camera

def camera(point, parts, **kw):
    return arm_movement.Camera(point, **kw) if tuple(parts) == (ARM,) else original(point, parts, **kw)

def install():
    """Adds the version in this process only; guard_bench.py and guard.py stay as they are."""
    guard_bench.VERSIONS, guard_bench.guard.camera = VERSIONS, camera

def cost():
    cases = {'still, detail': ('hard', lambda t: (0, 0), None), 'turn 60 px/s, detail': ('hard', lambda t: (.06 * t, 0), None),
             'turn 1000 px/s, detail': ('hard', lambda t: (t, 0), None), 'turn 1000 px/s, plain': ('plain', lambda t: (t, 0), None),
             'subject gone, detail': ('hard', lambda t: (.06 * t, 0), lambda t: (320, 240) if t < 42 else (-900, 0))}
    print('| scene | stock: median, most | with the ARM code: median, most | added code: median, most | stack used, original / added |\n|---|---|---|---|---|')
    for name, (kind, cam, subject) in cases.items():
        w, rows = session.World(500, kind, cam, subject or (lambda t: (320 + cam(t)[0] * .8, 240))), []
        times = session.frame_times(400)
        lowest = [1 << 32]
        for make in (session.Camera, lambda **kw: arm_movement.Camera(measure=True, **kw)):
            c = make(count=True)
            if type(c) is session.Camera:
                c.uc.hook_add(arm_movement.UC_HOOK_CODE, lambda uc, *_: lowest.__setitem__(0, min(lowest[0], uc.reg_read(arm_movement.A.UC_ARM_REG_SP))),
                              begin=0x1892874, end=0x189fd00)
            total = [c.live_frame(w.frame(t)).instructions for t in times][1:]
            rows.append((np.median(total), max(total)))
        rows.append((np.median(c.added[1:]), max(c.added)))
        top = arm_movement.tracker.STACK + arm_movement.tracker.STACK_LEN - 0x100
        print(f'| {name} | ' + ' | '.join(f'{a / 1e6:.2f} M, {b / 1e6:.2f} M' for a, b in rows) + f' | {top - lowest[0]} / {top - c.lowest} |', flush=True)

if __name__ == '__main__':
    if sys.argv[1:] == ['cost']:
        cost()
    else:
        multiprocessing.set_start_method("fork")         # the workers have to know the added version
        install()
        guard_bench.main()
