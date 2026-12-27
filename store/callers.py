#!/usr/bin/env python3
"""Who reaches a function: direct calls, tail jumps, and words or movw/movt pairs that hold its address, as a tree up to DEPTH.

  work/venv/bin/python store/callers.py ADDRESS[,ADDRESS...] [DEPTH]"""
import collections, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import fw, bisect, re

def functions():
    out = {}
    for name in ('ram.c', 'rec.c', 'ui.c'):
        with open(os.path.join(fw.W, 'c', name), errors='replace') as f:
            for line in f:
                m = re.match(r'//@ ([0-9a-f]{8}) size (\d+)', line)
                if m:
                    out[int(m[1], 16)] = int(m[2])
    return out
SIZES = functions(); STARTS = sorted(SIZES)

def owner(a):
    """Start of the decompiled function that holds a, or the nearest push before it (marked by None)."""
    i = bisect.bisect_right(STARTS, a) - 1
    return STARTS[i] if i >= 0 and a < STARTS[i] + SIZES[STARTS[i]] else fw.func(a)

class Index:
    def __init__(s):
        s.to = collections.defaultdict(set)
        for g in fw.segs:
            for t, p in g.calls.tolist(): s.to[t].add(('bl', p))
            for t, p in g.br.tolist():
                if t in SIZES and owner(p) != t: s.to[t].add(('b', p))
            for t, p in g.ptr.tolist(): s.to[t].add(('mov', p))
            for i, w in enumerate(g.w.tolist()):
                if w in SIZES: s.to[w].add(('word', g.base + 4 * i))
    def callers(s, a):
        return sorted(s.to.get(a, ()), key=lambda x: x[1])

if __name__ == '__main__':
    ix, depth = Index(), int(sys.argv[2]) if len(sys.argv) > 2 else 1
    seen = set()
    def show(a, level):
        for kind, p in ix.callers(a):
            o = owner(p); again = o in seen
            print('  ' * level + f'{kind} {p:#x}' + (f' in {o:#x}' if o else ' in ?') + (' (above)' if again else ''))
            if o and not again and level < depth and kind != 'word':
                seen.add(o); show(o, level + 1)
    for a in sys.argv[1].split(','):
        a = int(a, 16); print(hex(a), 'size', SIZES.get(a)); show(a, 1)
