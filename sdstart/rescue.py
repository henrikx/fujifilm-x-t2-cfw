#!/usr/bin/env python3
"""The rescue card: Fujifilm's whole firmware 4.41 as one ffboot.bin, started with the buttons (docs/sd-start.md). Unlike our other cards, whose loader takes the firmware
from flash, everything that runs comes from the card, so it starts even if the first blocks of flash hold nothing. Only from the official update file.
Where each part goes is from FujiMod's recipe for `xt2-441` (openfugaku-tools, catalog/recovery); every part's sum is checked here.
  sdstart/build.sh runs it; writes work/sdstart/2-rescue/"""
import hashlib, os, struct, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import cards
from cards import ROOT, card, read

SIZE, TABLE = 46505984, 0x950000                # the table of parts that the loader copies to TABLE
# where in memory, where in flash, length there, name of the unpacked copy in work/ or None, sha256 of the unpacked part (from the recipe)
PARTS = [(0, 0x20000, 262144, None, '621fff2dcb9f'), (0x40000, 0x60000, 113408, None, '3721aa21d38e'), (0x1e0000, 0x1270000, 4313740, None, 'a04b3c30d1f1'),
         (0x6f0000, 0x1830000, 590640, None, '1767b5a2896f'), (TABLE + 0x400, 0x130000, 243456, None, '6e35f861c0dd'), (0xa50400, 0x1b0000, 243456, None, '65f4472d39dd'),
         (0xb51000, 0x230000, 4584284, 'seg_230000.bin', '992b9f207182'), (0x13d4000, 0x440000, 7168000, 'seg_440000.bin', '303af230324e'), (0x24b7000, 0x820000, 8007680, None, '1b3d391590cd'),
         (TABLE, 0x120000, 1024, None, 'caed32aa3ca8')]
# in the loader: it asks `is the start a normal one` before it fetches the parts; now the answer is always that they are in memory. And no look for the mark of a whole installation in flash.
MARK, UI = 0x24200, 0x14da7ac                # mark.S, where the loader has nothing, and the one instruction of the firmware that leads to it
EDITS = {0x5a8: (0xe3530001, 0xe3530000), 0x5f4: (0xe3530001, 0xe3530000), 0x678: (0xe3530001, 0xe3530000), 0x4b0: (0xeb002a32, 0xe3a00000), TABLE + 8: (0, 1)}

def build():
    flash, out = card.flash(), bytearray(SIZE)
    for at, where, length, unpacked, want in PARTS:
        data = read(ROOT, 'work', unpacked)[:length] if unpacked else flash[where:where + length]
        if len(data) != length or not hashlib.sha256(data).hexdigest().startswith(want): raise SystemExit(f'the part for {at:#x} is not as expected')
        if any(out[at:at + length]): raise SystemExit('two parts in one place')
        out[at:at + length] = data
    for at, (old, new) in EDITS.items():
        if struct.unpack_from('<I', out, at)[0] != old: raise SystemExit(f'{at:#x} is {struct.unpack_from("<I", out, at)[0]:#x}')
        struct.pack_into('<I', out, at, new)
    mark = read(cards.BUILD, 'mark.bin')
    if any(b != 0xff for b in out[MARK:MARK + len(mark)]) or struct.unpack_from('<I', out, UI)[0] != 0xe92d4ff0: raise SystemExit('no place for the mark')
    out[MARK:MARK + len(mark)], out[UI:UI + 4] = mark, struct.pack('<I', cards.jump(UI, MARK))
    return bytes(out)

if __name__ == '__main__':
    cards.save('2-rescue', {'ffboot.bin': build(), 'ffsys.bin': card.build()[1], 'RESCUE.TXT': b'This card: rescue\r\n'})
