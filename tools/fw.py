"""Shared loader: the unpacked segments at their load addresses, plus ARM xref helpers."""
import numpy as np, re, struct, os
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work')
SEGS = [('seg_230000.bin', 0xb51000), ('seg_440000.bin', 0x13d4000), ('seg_820000.bin', 0x24b7000)]
class Seg:
    def __init__(s, n, b):
        s.name, s.base, s.d = n, b, open(os.path.join(W, n), 'rb').read()
        s.w = np.frombuffer(s.d[:len(s.d) & ~3], '<u4').astype(np.int64); s.end = b + len(s.d)
        w = s.w; imm = ((w >> 4) & 0xf000) | (w & 0xfff); rd = (w >> 12) & 15
        mw = (w & 0x0ff00000) == 0x03000000; mt = (w & 0x0ff00000) == 0x03400000
        L = []
        for k in range(1, 8):
            i = np.nonzero(mw[:-k] & mt[k:] & (rd[:-k] == rd[k:]))[0]
            L.append(np.stack([(imm[i + k] << 16) | imm[i], b + i * 4], 1))
        s.ptr = np.concatenate(L)
        i = np.nonzero((w & 0x0f000000) == 0x0b000000)[0]
        t = b + i * 4 + 8 + (((w[i] & 0xffffff) ^ 0x800000) - 0x800000) * 4
        s.calls = np.stack([t, b + i * 4], 1)
        i = np.nonzero((w & 0x0f000000) == 0x0a000000)[0]
        t = b + i * 4 + 8 + (((w[i] & 0xffffff) ^ 0x800000) - 0x800000) * 4
        s.br = np.stack([t, b + i * 4], 1)
segs = [Seg(*x) for x in SEGS]
def seg(a): return next((s for s in segs if s.base <= a < s.end), None)
def u32(a): s = seg(a); return struct.unpack_from('<I', s.d, a - s.base)[0] if s else None
def cstr(a):
    s = seg(a)
    if not s: return None
    e = s.d.find(b'\0', a - s.base); t = s.d[a - s.base:e]
    return t.decode() if 3 < len(t) < 200 and all(9 <= c < 127 for c in t) else None
def refs(a, lo=0, hi=0): return sorted({(hex(p), hex(v)) for s in segs for v, p in s.ptr.tolist() if a - lo <= v <= a + hi})
def words(a): return [hex(s.base + int(i) * 4) for s in segs for i in np.nonzero(s.w == a)[0]]
def callers(a): return [hex(p) for s in segs for t, p in s.calls.tolist() if t == a]
def func(a):
    s = seg(a); i = (a - s.base) // 4
    for j in range(i, max(0, i - 4000), -1):
        v = int(s.w[j])
        if (v & 0xffff4000) == 0xe92d4000 or (v == 0xe52db004): return s.base + j * 4
def find(txt):
    return [(hex(s.base + m.start()), s.d[m.start():m.end()].decode('latin1')) for s in segs for m in re.finditer(txt.encode(), s.d)]
