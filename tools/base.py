#!/usr/bin/env python3
"""base.py IMAGE : vote for the load address from movw/movt + literal pointers landing on string starts."""
import sys, re, struct, numpy as np
d = open(sys.argv[1], 'rb').read()
strs = np.array([m.start() + 1 for m in re.finditer(rb'\x00[A-Za-z%\[<>!][ -~]{7,}\x00', d)], dtype=np.int64)
w = np.frombuffer(d[:len(d) & ~3], '<u4').astype(np.int64)
imm = ((w >> 4) & 0xf000) | (w & 0xfff); rd = (w >> 12) & 15
mw = (w & 0x0ff00000) == 0x03000000; mt = (w & 0x0ff00000) == 0x03400000
p = []
for k in (1, 2, 3):
    ok = mw[:-k] & mt[k:] & (rd[:-k] == rd[k:]); p.append(((imm[k:] << 16) | imm[:-k])[ok])
p = np.unique(np.concatenate(p)); print('strings', len(strs), 'movw/movt pointers', len(p))
from collections import Counter
c = Counter()
for s in strs[:: max(1, len(strs) // 1500)]:
    b = p - s; b = b[(b >= 0) & (b % 0x1000 == 0)]; c.update(b.tolist())
print([(hex(a), n) for a, n in c.most_common(6)])
