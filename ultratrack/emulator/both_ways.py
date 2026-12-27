#!/usr/bin/env python3
"""Can Fuji's scan code look to both sides and then go on? The plans are written by the debugger, where on_plan() would write them.

  emulator/python.sh ultratrack/emulator/both_ways.py HOW PLACE [BACK [PRESS]]
HOW: three (nearer, farther, on: three plans in one request) or one (from 2.5 depths farther to 2.5 nearer in one plan, then on); half: the same with half the step; side: the picture at the
held distance and one 2.5 depths towards PLACE; from0: from the held distance that way, 2 pictures. PLACE: where the subject is now, BACK: the background, in depths
of field from the held distance, larger is nearer. PRESS: full, or off for letting go, so many ms after the first plan."""
import os, struct, sys
how, place = sys.argv[1], float(sys.argv[2])
back = float(sys.argv[3]) if len(sys.argv) > 3 else None
press = sys.argv[4:]
sys.argv = [sys.argv[0], 'found']
sys.path[:0] = ['/proj/ultratrack/emulator', '/proj/emulator']
import camera, ours_short_search as o
from lens import FASTEST, SUMS as o_sums
marks, shot = {}, []
D, S = o.DEPTH, o.SUBJECT
PLACES = 0x1c2794c
MOVE = 0x18013a4
s = o.Run(); c = s.c
s.quiet = True
one = lambda x, at: .1 + .9 / (1 + ((x - at) / (4 * D)) ** 2)
on = False
def blocks(at):
    if not on: return [one(at, S)] * 49
    where, behind = S + place * D, S + (back if back is not None else place - 6) * D
    return [one(at, where if k % 7 < 2 else behind) for k in range(49)]
s.lens.blocks = blocks
n, plans, calls, kept = 0, [], 0, {}
def write(core, start, end, step):
    """What on_plan() writes, and Fuji's model of the movement."""
    global calls
    P = o.PLAN
    way, size = end < start, abs(step)
    kept.setdefault('plan', c.read(P, 0x1ac)); c.write(P, kept['plan'])      # Fuji leaves a plan that says "no more" empty, or with the last scan's results in it
    speed = size * 1000000 // c.word(0x1b48178)
    c.write(P + 1, [9, way, way])
    c.write(P + 4, struct.pack('<6h', 0, start, start, end, c.word(P + 0xc, 'h'), -size if way else size))
    c.write(P + 0x10, struct.pack('<IHH', speed, size * 10, size * 100 // D)); c.write(P + 0x1c, struct.pack('<3I', *[speed] * 3)); c.write(P + 0x170, [0])
    calls = c.reg(core, 'sp')
    for r, v in ((0, P), (1, speed), (2, 0), (14, 0x17b72f4), (15, MOVE)): s.lens.set(core, r, v)
def plan(core):
    global n, calls
    if calls and c.reg(core, 'sp') == calls:
        calls = 0; s.say(f'plan {n} written'); return
    if not on: return
    before = c.word(c.word(o.SCAN) + 1, 'B')
    s.say(f'make_plan returns: before {before}, Fuji wants kind {c.word(o.PLAN + 1, "B")}, plan {n}')
    if how == 'where' and before:
        base = c.word(PLACES)
        for low, size in ((base, 0x1ea9d8), (0x1b00000, 0x300000), (base - 0x100000, 0x100000), (base + 0x81a000, 0x3000)):
            try: mem = c.read(low, size)
            except Exception as e: print(hex(low), e); continue
            for (k, off), v in marks.items():
                for i in (0, 49 + 8, 98 + 8, 147 + 8, 196 + 8, 245 + 8, 294 + 8, 343 + 8, 8, 9, 15):
                    if i >= len(v): continue
                    at = mem.find(struct.pack('<I', v[i]))
                    while at >= 0:
                        print(f'    picture {k} order+{off:x} filter {i // 49} block {i % 49} at {low + at:x} = log + {low + at - base:x}'); at = mem.find(struct.pack('<I', v[i]), at + 4)
        print('log', hex(base))
        return c.write(o.PLAN + 1, [3])
    todo = plans[n] if n < len(plans) else None
    if before == 0 and n: return                     # the next request
    n += 1
    if todo is None: return c.write(o.PLAN + 1, [3])
    a, b, step = todo
    a = round(s.lens.now()) if a is None else S + round(a * D)
    write(core, a, S + round(b * D), round(step * D))
way = 1 if place > 0 else -1
plans = {'three': [(None, 2.5, 2.5), (None, -3.75, 2.5), (None, 12.5 * way, 2.5)], 'one': [(-3.75, 3.75, 2.5), (0, 10 * way, 2.5)], 'where': [(-3.75, 3.75, 2.5)], 'scan': [(0, 10 * way, 2.5)],
         'half': [(-1.875, 1.875, 1.25), (0, 10 * way, 2.5)], 'side': [(-1.25 * way, 3.75 * way, 2.5), (0, 10 * way, 2.5)], 'from0': [(0, 5 * way, 2.5), (0, 10 * way, 2.5)]}[how]
s.stops[0x17b72f4] = plan
seen = set()
old_scale = s.lens.scale
def scale(core):
    if on and s.lens.asked and c.reg(core, 'sp') == s.lens.asked[0]:
        order = s.lens.asked[1]
        log = c.word(PLACES)
        to = [c.word(order + k) - log for k in (4, 8, 0xc, 0x10, 0x14, 0x18)]
        old_scale(core)
        ks = s.lens.blocks(s.lens.sample[0])
        if how == 'where':                          # every filter its own values, to find them again
            for m, (offset, count, full) in enumerate(o_sums):
                a = c.word(order + offset)
                if offset != 0xc and a:
                    v = [int(full * ks[i % 49] * (1 + (i // 49 + 4 * (offset == 0x10)) * .01)) + i for i in range(count)]
                    c.write(a, struct.pack(f'<{count}I', *v)); marks[len(shot), offset] = v
            shot.append(round((s.lens.sample[0] - S) / D, 2))
        s.say('picture at', s.lens.sample and round((s.lens.sample[0] - S) / D, 2), 'number', c.word(order, 'h'), 'in the log at', *map(hex, to))
    else: old_scale(core)
s.lens.scale = scale
def result(core):
    if on and s.records[-1][1] >= 7:
        r = s.now
        print('    points', *(f'{c.word(r+0xdc+20*k,"B")}:{(c.word(r+0xde+20*k,"h")-S)/D:.1f}' for k in range(25)), 'peak', (c.word(r + 0x4b2, 'h') - S) / D)
        S_ = c.word(o.SCAN); print('    result', c.word(S_ + 0x8c, 'B'), 'inside', c.word(S_ + 0x160, 'B'))
    o.Run.result(s, core)
s.stops[0x1769a44] = result
states = []
def watch_state():
    v = c.word(0x1c6d8a0)
    if not states or states[-1] != v: states.append(v); s.say('state', v)
for a in (0x183d008, 0x183d888, 0x17527d0, 0x1752860, 0x17529ec, 0x1752a48, 0x1752ab8, 0x1752bd8, 0x1752ca0, 0x17529a4, 0x176dda4, 0x176e7bc, 0x1752744, 0x175298c, 0x176b2e8, 0x176b2bc):
    s.stops[a] = lambda core, a=a: on and s.say('at', hex(a), 'from', hex(c.reg(core, 'lr')), 'r0', hex(c.reg(core, 'r0')), *(('driver', c.word(0x1cf5a64,'B'), 'kind', c.word(0x1cf5ac8,'B'), c.read(0x1cf5a76, 8).hex(' ')) if a >> 12 == 0x183d else ()))
o.held(s)
on = True
s.ask(1)
w = c.ms
try:
    while c.ms < w + 600:
        s.run(2); watch_state()
        if press and n and c.ms > plan_at + float(press[1]):
            s.say(press[0].upper()); (c.half_press(False) if press[0] == 'off' else c.pin(camera.S2, False)); press = []
        if not n: plan_at = c.ms
except Exception as e: print('STOP', str(e)[:300])
s.end()
