#!/usr/bin/env python3
"""The test build that measures (measure/measure.c, README.md here) in the whole emulated camera, started from the card: two half presses, the list after each, its other five pages after the second.

  emulator/python.sh measure/try_measure.py [measure]   pictures: work/emu-out/NAME-*.png

The times it shows are the emulator's, not the camera's.
"""
import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
NAME = (sys.argv[1:] or ['measure'])[0]
os.environ['ALL_BUILT'] = os.path.join(ROOT, 'work', 'all-' + NAME)
sys.argv = [sys.argv[0], 'nothing']                     # try_all.py runs what it is told
sys.path[:0] = [os.path.join(ROOT, d) for d in ('all', 'menu')]
import try_all, files

with open(os.path.join(ROOT, 'ultratrack', 'sim', 'follow_arm.py')) as o:         # its MEASURE; the module itself needs Unicorn, which is not in this container
    code = o.read()
NAMES = eval(code[code.index('\nMEASURE = ') + 11:].split(')', 1)[0] + ')')

t = try_all.FromCard()
t.name = NAME
text = files.symbols('follower')['m'] + 4 * len(NAMES)              # measure.c, m.text
def shown(what):
    rows = [t.c.read(text + 58 * k, 58).decode('utf-16-le').split('\0')[0] for k in range(4)]
    print(what, rows, 'failure', t.c.b.failure(), flush=True)
    t.run(1500); t.c.screenshot(f'{NAME}-{what}')
t.turn('C'); t.keys('menu left down right down right'); shown('0-before')
while t.list()[1] != 0:                                 # WIDE/TRACKING
    t.keys('up')
t.keys('menu menu menu'); t.half_press(1500); print('starts', len(t.starts), 'results', len(t.ended))
t.keys('menu right'); shown('1-wide')
while t.list()[1] != 9:
    t.keys('down')
t.keys('menu menu menu'); t.half_press(700); print('starts', len(t.starts), 'results', len(t.ended))
t.keys('menu right'); shown('2-ultratrack')
t.keys('left right'); shown('2-parts'); t.keys('left right'); shown('2-probes'); t.keys('left right'); shown('2-size'); t.keys('left right'); shown('2-focus'); t.keys('left right'); shown('2-focus-more')          # each opening the next page
t.keys('down up'); shown('2-the-same')                   # not when the cursor moves
t.keys('menu menu menu')                                # the longest numbers, made up, to see that they fit
m, names = files.symbols('follower')['m'], NAMES
for name, v in dict(frames=2345, sum=2345 * 113700, most=117200, start=108500, missed=13, dropped=113, dropped_before=0, records=195, first=1000, last=3000, refused=99999, held=1512).items():
    t.c.write(m + 4 * names.index(name), v.to_bytes(4, 'little'))
t.keys('menu right')
while not t.c.read(text, 4).startswith('AV'.encode('utf-16-le')):       # each opening shows the next page
    t.keys('left right')
shown('3-made-up')
overlay, commands = t.start.flash()
print('flash changed', any(overlay), 'commands', len(commands), 'not as patched', t.failed)
