#!/usr/bin/env python3
"""unlz.py IMAGE OFFSET OUT : unpack one Fujifilm LZ segment of the inverted firmware.
Header (5 LE words): unpacked size, packed size (incl. header), pages, page size, 4.
Stream: c<0x80 -> c literals; else 16-bit BE token: dist = bits 14..4, len = bits 3..0."""
import sys, struct, collections
def unpack(d, off):
    usize, psize, pages, page, four = struct.unpack_from('<5I', d, off)
    print(f'usize {usize:#x} psize {psize:#x} pages {pages} page {page:#x} flag {four}')
    s = d[off + 20:off + psize]; o = bytearray(); i = 0; lens = collections.Counter()
    while i < len(s) and len(o) < usize:
        c = s[i]
        if c < 0x80:
            o += s[i + 1:i + 1 + c]; i += 1 + c
            if c == 0: lens['lit0'] += 1
        else:
            t = (c << 8 | s[i + 1]) & 0x7fff; i += 2
            n = t & 15; dist = t >> 4; lens[n] += 1
            if dist == 0 or dist > len(o):
                print(f'bad token {t:#x} at in {i-2:#x} out {len(o):#x}'); break
            for _ in range(n): o.append(o[-dist])
    print(f'in used {i:#x} of {len(s):#x}, out {len(o):#x}, rest {s[i:i+16].hex()}'); print(sorted(lens.items(), key=str))
    return bytes(o)
if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    open(sys.argv[3], 'wb').write(unpack(d, int(sys.argv[2], 0)))
