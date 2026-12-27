"""A burst after a half press: what preferring the subject's points (guard.Wait) changes, and what refusing all of them would cost.

  work/venv/bin/python ultratrack/sim/burst.py [seeds]        made-up readings, 20 records at half press, then 30 of a burst, 125 ms apart

ok: the original counts the record as in focus; again: it measures a second time before the picture (+0x158b 0); scan: the next request may not use phase
detection (+0x158c 0); off: focus more than 3 depths of field beside the subject, for one that moves also what it covers in 250 ms.
"""
import sys
import numpy as np
import point_choice as pc
from guard import Wait

class Refuse(Wait):
    """As at half press, but nothing held: not what is built."""
    def __call__(s, c, *a):
        mode, c.mode = c.mode, pc.MODE
        try:
            return super().__call__(c, *a)
        finally:
            c.mode = mode

RULES = {'original': lambda: None, 'preferred': Wait, 'all refused': Refuse}
#        name: (readings at the follower's point, beside it, depths/s, records lost at half press, in the burst, share of background seen at the follower's point)
CASES = {'good': (.9, .8, 0, 0, 0, 0), 'subject weak': (.4, .2, 0, 0, 0, 0), 'follower\'s point sees past the edge': (.9, .8, 0, 0, 0, .4),
         'goes away': (.9, .8, -20, 0, 0, 0), 'comes closer': (.9, .8, 25, 0, 0, 0), 'lost for 2 s': (.9, .8, 0, 0, 16, 0), 'lost for 2.5 s before it too': (.9, .8, 0, 75, 16, 0)}

def run(rule, case, seed):
    own, ring, speed, early, late, past = CASES[case]
    rng, w = np.random.default_rng(seed), RULES[rule]()
    c, t, x, out = pc.Choice(prevention=w), 1000., 2000., []
    for k in range(20 + early + 30):
        n = k - 20 - early
        burst, gap = n >= 0, 125 if n >= 0 else 33
        t += gap
        x += speed * pc.DEPTH * gap / 1000
        c.mode, lost, sure, points = pc.BURST if burst else pc.MODE, 20 <= k < 20 + early or 0 <= n < late, rng.random() < .9, {}
        for p in pc.POINTS:
            near, there, ok = max(abs(p[0] - 6), abs(p[1] - 3)) <= 1 and not lost, p == (6, 3), rng.random()
            behind = not near or burst and there and rng.random() < past
            share = .8 if not near else (own if there else ring) if burst else .9
            points[p] = (0, int((1400 if behind else x) + rng.normal(0, 20))) if ok < share else (2, 0)
        if w:
            w.lost, w.sure_of_it = lost, sure and not lost
        r = c.step(int(t), points, (6, 3), lost=lost)
        if burst:
            flag = lambda at: c.e.read(c.record() + at, 'B') == 0
            out.append((r.ok == 1, flag(0x158b), flag(0x158c), abs(r.output - x) > (3 + .25 * abs(speed)) * pc.DEPTH))
    return out

if __name__ == '__main__':
    seeds = range(int((sys.argv[1:] or [20])[0]))
    print(f'% of the records{"":24}' + ''.join(f'{r:>28}' for r in RULES) + '\n' + ' ' * 40 + '      ok again  scan   off  ' * len(RULES))
    for case in CASES:
        rows = [100 * np.mean([o for s in seeds for o in run(rule, case, s)], axis=0) for rule in RULES]
        print(f'{case:40}' + ''.join('  ' + ''.join(f'{v:6.1f}' for v in r) + '  ' for r in rows))
