#!/usr/bin/env python3
"""Is the copy of the camera's flash good? Compares the two files that the card `1-backup` wrote, with each other and with Fujifilm's 4.41 (docs/stored-data.md, "A good one").
  work/venv/bin/python sdstart/backup.py FLASH1.BIN FLASH2.BIN        reads only; prints one line a check, last GOOD, GOOD BUT ASK FIRST or NOT GOOD
The files hold this one camera's adjustments, settings and serial number: private, never into git and never sent anywhere."""
import struct, sys
import cards
SIZE, PART, FIRMWARE = 64 << 20, 0x80000, 0x3310000             # the firmware's own blocks end at FIRMWARE, then the mark, then what belongs to the camera
ADJUSTMENTS, ADJUSTMENTS_END, DEFAULTS, MARK = 0x3840000, 0x3a40000, 0x0c0000, 0x331001e

def empty(one, least=0x10000):
    """[(from, to)] among the adjustments, all ff or all 00 for 64 KB or more. Nobody knows how much of them a real camera fills; but a reading that failed the same way twice looks like this."""
    out, start = [], None
    for at in range(ADJUSTMENTS, ADJUSTMENTS_END + 1, 0x1000):
        part = one[at:at + 0x1000]
        if at < ADJUSTMENTS_END and (not part.strip(b'\xff') or not part.strip(b'\0')): start = at if start is None else start
        elif start is not None:
            if at - start >= least: out.append((start, at))
            start = None
    return out

def checks(one, two, stock):
    """[(what, good)]"""
    half = lambda at: struct.unpack_from('<H', one, at)[0]
    if len(one) != SIZE or len(two) != SIZE: return [(f'both files have {SIZE} bytes', False)]
    seen, twice = {}, []
    for at in range(0, SIZE, PART):
        part = one[at:at + PART]
        if part.strip(b'\xff') and part.strip(b'\0'):
            if hash(part) in seen: twice.append(hex(at))
            seen[hash(part)] = at
    other = [hex(at) for at in range(0, min(FIRMWARE, len(stock)), 0x1000) if one[at:at + 0x1000] != stock[at:at + 0x1000]]
    return [('the two readings are the same', one == two), (f'no part comes twice {twice[:4] or ""}', not twice), (f'the firmware is Fujifilm\'s 4.41 {other[:4] or ""}', not other),
            ('the mark of a whole installation', half(MARK) == 0xaaaa), ('the mark of the adjustments', half(ADJUSTMENTS + 0x202) == 0xaa55),
            ('the adjustments are a camera\'s own, not the defaults', one[ADJUSTMENTS:ADJUSTMENTS + 0x20000] != one[DEFAULTS:DEFAULTS + 0x20000])]

if __name__ == '__main__':
    files = [cards.read(f) for f in sys.argv[1:3]]
    result, blank = checks(*files, cards.card.flash()), empty(files[0])
    for what, good in result: print('good' if good else 'BAD ', what)
    good = all(g for _, g in result)
    if blank: print(f'LOOK  {sum(b - a for a, b in blank) >> 10} of {ADJUSTMENTS_END - ADJUSTMENTS >> 10} KB of the adjustments are empty:', *(f'{a:#x}-{b - 1:#x}' for a, b in blank))
    print(('GOOD BUT ASK FIRST' if blank else 'GOOD') if good else 'NOT GOOD'); sys.exit(not good)
