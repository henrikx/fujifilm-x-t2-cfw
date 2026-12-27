#!/usr/bin/env python3
"""The pages of single contrast points in the whole firmware, after scans in which every point has a best place of its own. First all/build.sh measure.

  emulator/python.sh measure/single_points.py [measure|measure-locked]        pictures: work/emu-out/points-*.png; the typed rows go through measure/typed.py

What is made up: the lens and each block's contrast (lens.py), the square's place and that the follower is sure (ours_short_search.py). First Fuji's own scans at AF-ON:
subject 3000 in the blocks of columns 0 and 1, the background 6 depths behind in all others, column 4 flat; then the square goes to the side, the subject comes 5 depths nearer, and a short
search of ours."""
import random, sys
BUILD = (sys.argv[1:] or ['measure'])[0]
sys.argv = [sys.argv[0], 'found', BUILD]
sys.path[:0] = ['/proj/ultratrack/emulator', '/proj/emulator', '/proj/measure']
import ours_short_search as o, files, typed
import struct
D, S = o.DEPTH, o.SUBJECT

noise = random.Random(4)
s = o.Run()
s.quiet = True
s.c.write(o.CHOICE, [0])                             # ULTRATRACK, whatever the menu has set on the way
best = lambda: [s.where if k % 7 < 2 else S - 6 * D for k in range(49)]
def blocks(at):
    return [(.3 if k % 7 == 4 else .1 + .9 / (1 + ((at - p) / (4 * D)) ** 2)) * (1 + noise.gauss(0, .02)) for k, p in enumerate(best())]
s.lens.blocks = blocks
sym = s.sym
def candidates(core):
    r = s.now
    kind = s.c.word(r + 4, 'B')
    if kind > 6:
        t = s.c.read(s.c.word(0x1c2794c) + 0x1e6d78, 49 * 12)
        print(f'{s.c.ms - s.zero:.0f} ms, request {kind}, window {s.c.word(r + 0x12, "H")}, PEAK', s.c.word(r + 0x4b2, 'h'), 'pick', s.c.word(r + 0xe, 'B'), 'output', s.c.word(r + 0x1572, 'h'), 'chosen', s.c.word(r + 0x1576, 'B'))
        for k in range(5):
            print('   ', [(s.c.word(r + 0xdc + 20 * i, 'B'), s.c.word(r + 0xde + 20 * i, 'h'), s.c.word(r + 0xec + 20 * i, 'B')) for i in range(5 * k, 5 * k + 5)], [(t[12 * (7 * k + i)], t[12 * (7 * k + i) + 1]) for i in range(5)])
    old(core)
old = s.result
s.stops[0x1769a44] = candidates

s.stops[0x18936b8] = lambda core: s.c.write(o.CHOICE, [0])      # the press takes the choice from the menu's own place again
o.held(s)
s.where = S + 5 * D; s.ask(1); s.run(500)
s.c.half_press(False); s.run(1000)
print(*((k, hex(s.shared(k))) for k in ('pressed', 'active', 'choice', 'followed', 'told_count', 'searched', 'asked_count')))
print('failure', s.c.b.failure())

def keys(names):
    for n in names.split():
        s.c.key(n); s.c.run(150); s.c.key(n, False); s.c.run(900)
text = sym['m'] + 4 * len(eval((code := open('/proj/ultratrack/sim/follow_arm.py').read())[code.index('\nMEASURE = ') + 11:].split(')', 1)[0] + ')'))
page = lambda: [s.c.read(text + 58 * k, 58).decode('utf-16-le').split('\0')[0] for k in range(4)]
keys('menu right')                                 # the menu still stands at AF MODE
s.c.screenshot('points-list')
rows = {}
for n in range(12):
    p = page()
    print(n + 1, p, flush=True)
    if p[0][:2] in ('A1', 'A5', 'B1', 'B5', 'C1', 'C5'):
        s.c.run(600); s.c.screenshot('points-' + p[0][:2])
        rows.update({r[:2]: r for r in p})
    keys('left right')
print(*(typed.show(k, v) for k, v in typed.read('\n'.join(rows.values())).items()), sep='\n')
