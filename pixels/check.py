#!/usr/bin/env python3
"""Tests for bad-pixels-in-video.md, all with the firmware's own code in Unicorn.   work/venv/bin/python -I pixels/check.py

1. Movies and live view never get the list that PIXEL MAPPING makes (that photos do: pixels/watch.py, in the emulator).
2. The filter that finds bad pixels by itself: off below step 900 in movies; with four words changed per table it runs from ISO 200 on.
3. The format of the list PIXEL MAPPING writes, and the same pixels in 4K coordinates."""
import os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lists import COPY, USER, Firmware, table

FILTER, PACK = 0x15a96e4, 0x15adf2c
FHD, UHD = 0x1970f54, 0x19724f8                     # tables of the filter: ten rows (gain steps) of five ids; a row's first id is the weakest level's limit
ROW, FIRST_ON = 0x14, 4                             # rows 0-3 are "never" in the defaults, row 4 is the first with level 1
CHANGE = {t + ROW * r: (t + ROW * FIRST_ON) for t in (FHD, UHD) for r in range(FIRST_ON)}     # address: where its new word comes from
DX, DY = 460 - 52, (4032 - 2976) // 2               # 4K inside the photo; DY supposes that it is in the middle, as its columns are

def word(s, a): return struct.unpack('<I', s.u.mem_read(a, 4))[0]
def level(s, kind, gain, time=558):
    return bytes(s.u.mem_read(0x3e00200, 20)) if s.call(FILTER, kind, time, gain, 0x3e00200) else None

def pack(x, y, kind, spread): return x | kind << 14 | y << 18 | spread << 32            # 36 bits
def unpack(v): return v & 0x3fff, v >> 18 & 0x3fff, v >> 14 & 7, v >> 32 & 15
def read_list(raw, n):
    bits = int.from_bytes(raw, 'little'); return [bits >> 36 * i & (1 << 36) - 1 for i in range(n)]
def to_4k(entry):
    """The same pixel in the 5216 x 2976 pixels that 4K reads, or None. Both offsets are multiples of 6, so the colour pattern fits as it is."""
    x, y, kind, spread = unpack(entry); x -= DX; y -= DY
    return pack(x, y, kind, spread) if 0 <= x < 5216 and 0 <= y < 2976 else None

def lists():
    for mode, (name, kind, halves, memory) in table().items():
        for at in [h[0] for h in halves if h] + ([memory[0]] if memory else []):
            assert not COPY + USER <= at < COPY + USER + 0x1280, hex(mode)

def filter_():
    s = Firmware(); before = {(k, g): level(s, k, g) for k in (5, 6, 7) for g in range(400, 1700, 50)}
    assert all((v is None) == (g < 900) for (k, g), v in before.items()), 'limits'
    for at, source in CHANGE.items():
        print(f'  {at:#x}: {word(s, at):#x} -> {word(s, source):#x}'); s.u.mem_write(at, bytes(s.u.mem_read(source, 4)))
    after = {k: level(s, *k) for k in before}
    assert all(after[k, g] == (v or before[k, 900]) for (k, g), v in before.items())
    others = {(k, g): level(s, k, g) for k in (0, 1, 8, 9, 14, 17) for g in range(400, 1700, 50)}; t = Firmware()
    assert others == {k: level(t, *k) for k in others}
    print('filter: with the change level 1 from the lowest gain on, from 900 on as before, photos\' live view as before')

def format_():
    s = Firmware(); rnd = random.Random(1); pixels = [(rnd.randrange(2, 6030), rnd.randrange(2, 4030), rnd.randrange(8), rnd.randrange(16)) for _ in range(128)]
    out, records = 0x3e01000, 0x3e10000
    s.u.mem_write(0x3e00000, bytes(0x40)); s.u.mem_write(0x3e0001c, struct.pack('<I', out)); s.u.mem_write(out, bytes(0x1280))
    s.u.mem_write(records, bytes(0x2800)); s.u.mem_write(records, b''.join(struct.pack('<HHBBBBBB', x, y, 0, k, a, 0, 0, 0) for x, y, k, a in pixels))
    s.call(PACK, 0x3e00000, records, len(pixels))
    raw = bytes(s.u.mem_read(out, 0x1280)); assert raw[0] == 128 and raw[0x1240] == 128
    got = read_list(raw[0x40:], 128); assert [unpack(v) for v in got] == pixels
    assert DX % 6 == 0 == DY % 6; inside = [v for v in map(to_4k, got) if v is not None]
    print(f'format: 128 pixels written by the firmware read back the same; {len(inside)} of them lie in 4K')

if __name__ == '__main__':
    lists(); print('lists: no live view or movie mode uses the list of PIXEL MAPPING'); filter_(); format_()
