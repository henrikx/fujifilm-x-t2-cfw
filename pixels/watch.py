#!/usr/bin/env python3
"""What the whole emulated camera loads into the two units that correct bad pixels: for a photo, and in movie mode.

  emulator/python.sh pixels/watch.py photo|movie|movie-filter      a minute or two each; movie-filter: with the changed words of check.py

Made-up lists are put in the emulated copy of the adjustments, one place per list; the emulated flash is not touched. The list of a photo is
seen as an address in a register, the lists of the movie as the table the firmware writes into the unit in the stream."""
import collections, os, struct, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(ROOT, 'emulator'))
from camera import Camera, CONFIGURATION, S2
WHAT = sys.argv[1]
WRITE, DIAL, MOVIE, ISO = 0x5ab4c, 0x37c0, 7, 0x1d6fa70                     # the firmware's store to a register: (address, value)
STREAM, OTHER, MEMORY = 0xfff3b, 0xfff3f, 0xfff7e
FIRST = {0x52000: (0x2584, 0x100), 0x56000: (0x2586, 0x200)}                # Full HD, both halves of the columns: where the count is, mark in x
c = Camera('M'); c.run(16500); copy = c.word(CONFIGURATION)
put = lambda at, fmt, *v: c.write(copy + at, struct.pack('<' + fmt, *v))
for at, (count, mark) in FIRST.items():
    put(count, 'H', 3); [put(at + 4 * i, 'HH', 100 + mark + i, 200 + i) for i in range(3)]
put(0x2306, 'H', 2); put(0x2309, 'H', 2)
for at in (0xc0000, 0xc1240): put(at, 'HBHH', 2, 0, 0x64, 1)                # the list of PIXEL MAPPING: two pixels
if WHAT == 'movie-filter':
    for table in (0x1970f54, 0x19724f8):
        for row in range(4): c.write(table + 0x14 * row, c.read(table + 0x50, 4))
seen, runs = collections.OrderedDict(), []
def store(core):
    a, v = c.reg(core, 'r0'), c.reg(core, 'r1')
    if a >> 12 in (STREAM, OTHER, MEMORY): seen[a] = v
    if a == 0xfff7e00c: runs.append(hex(v - copy))
stops = {WRITE: store}
if WHAT == 'photo':
    c.half_press(True); c.run(1200, stops); c.pin(S2, False); c.run(600, stops); c.pin(S2, True); c.half_press(False); c.run(5000, stops)
    print('lists for the photo in memory, as places in the adjustments:', runs, '(0xc0040 is the one of PIXEL MAPPING)')
else:
    low, high = sorted(struct.unpack('<HH', c.read(copy + DIAL + 4 * MOVIE, 4))); c.b.xpp_adc_input('adc', 1, (low + high) // 2); c.run(3000, stops)
    print(f'sensor mode {c.word(0x1d6fa6c, "B"):#x}, gain step {c.word(ISO, "h")}, lists for frames in memory: {runs}')
for a, v in sorted(seen.items()):
    if a & 0xfff in range(0x200, 0x20c, 4) and a >> 12 != MEMORY: print(f'  list in the stream {a:x} = {v:08x}: x {v & 0x1fff}, y {v >> 16 & 0x1fff}')
    if a & 0xfff in range(0x158, 0x16c, 4) and a >> 12 != MEMORY: print(f'  filter {a:x} = {v:08x}')
print('  others', ' '.join(f'{a & 0xfffff:x}={v:x}' for a, v in seen.items() if a >> 12 == STREAM and a & 0xfff < 0x158))
c.b.close()
