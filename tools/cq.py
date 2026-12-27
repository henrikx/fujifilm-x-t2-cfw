#!/usr/bin/env python3
"""cq.py f ADDR.. : print decompiled functions; cq.py g REGEX [LO HI] : functions with matching lines."""
import sys, re, os
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'c')
F = {}
for n in ('ram.c', 'rec.c', 'ui.c'):
    for p in open(os.path.join(W, n)).read().split('//@ ')[1:]:
        h, b = p.split('\n', 1); F[int(h.split()[0], 16)] = b.strip()
def containing(a):
    k = [x for x in F if x <= a]; return max(k) if k else None
if __name__ == '__main__':
    if sys.argv[1] == 'f':
        for a in sys.argv[2:]:
            a = containing(int(a, 16)); print(f'//@ {a:#x}\n{F[a]}\n')
    else:
        r = re.compile(sys.argv[2]); lo, hi = (int(x, 16) for x in (sys.argv[3:5] or ('0', 'ffffffff')))
        for a in sorted(F):
            if lo <= a < hi:
                m = [l.strip() for l in F[a].split('\n') if r.search(l)]
                if m: print(f'{a:#x} [{len(F[a])}] ' + ' | '.join(m[:4])[:260])
