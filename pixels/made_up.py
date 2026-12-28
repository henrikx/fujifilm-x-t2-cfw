"""Made-up lists of bad pixels as the camera has them, and what the units must receive with pixels/pixels.c, worked out in a second way (tests/test_pixels.py, pixels/watch.py)."""
import random
FHD, FAST, UHD, PHOTO = 0x1e, 0x21, 0x1b, 0x24             # sensor modes; the last one is the live view between photos
FILMS = {FHD: (0x52000, 0x2584, 0, 289, 2, 6032, 1724), FAST: (0x5a000, 0x2588, 0, 1, 4, 6032, 1008), UHD: (0xac000, 0x2448, 408, 528, 2, 5216, 1488)}

def fields(mode, x, y):
    """The two fields of an entry by its place in the colour pattern, as seen in one camera's lists."""
    if x % 3 < 2:
        return 1, 1 + x % 3
    row = FILMS[mode][3] + FILMS[mode][4] * y
    return {FHD: {1: (0, 1), 3: (0, 0), 5: (2, 2)}, FAST: {1: (2, 2), 5: (0, 1), 3: (0, 0)}, UHD: {0: (0, 0), 2: (2, 2), 4: (0, 1)}}[mode][row % 6]

def entry(mode, x, y):
    a, b = fields(mode, x, y)
    return x >> 1 | a << 13 | y << 16 | b << 29

def expected(mode, factory, pixels):
    """{half: [entries]}: factory: {half: [(x, y)]} in the list's own places, pixels: [(x, y)] in the raw picture"""
    _, _, dx, first, step, w, h = FILMS[mode]; more = set()
    for X, Y in pixels:
        x, y = X - dx, (Y - first) / step
        if y == int(y) and 2 <= x < w - 2 and 2 <= y < h - 2:
            if mode != UHD and Y % 6 in (1, 5):                 # the pairs of green pixels: the first is shown twice, the second never read
                more |= {(x, int(y)), (x + 1, int(y))} if X % 3 == 0 else {(x, int(y))} if X % 3 == 2 else set()
            else:
                more.add((x, int(y)))
    return {h: [entry(mode, x, y) for y, x in sorted({(y, x) for x, y in factory[h]} | {(y, x) for x, y in more if x & 1 == h})] for h in (0, 1)}

def pack(entries):
    bits = sum((x | kind << 14 | y << 18 | spread << 32) << 36 * i for i, (x, y, kind, spread) in enumerate(entries))
    return bits.to_bytes((9 * len(entries) + 1) // 2, 'little')

def unpack(raw, n):
    bits = int.from_bytes(raw, 'little')
    return [(v & 0x3fff, v >> 18 & 0x3fff, v >> 14 & 15, v >> 32) for v in (bits >> 36 * i & (1 << 36) - 1 for i in range(n))]

def made_up(mode, seed, n=700):
    """A factory list as a real one: any place, and in the rows with pairs both or none"""
    r, (_, _, _, first, step, w, h), out = random.Random(seed), FILMS[mode], {0: set(), 1: set()}
    for _ in range(n):
        x, y = r.randrange(4, w - 4), r.randrange(3, h - 3)
        for x in (x - x % 3, x - x % 3 + 1) if mode != UHD and (first + step * y) % 6 in (1, 5) and x % 3 < 2 else (x,): out[x & 1].add((x, y))
    return {k: sorted(v) for k, v in out.items()}

def pixels(seed, n=120):
    """As PIXEL MAPPING writes them: sorted by row and column, and which neighbours to use"""
    r = random.Random(seed)
    return [(x, y, (0, 5, 4, 3, 1, 7)[x % 6], (4, 12, 13, 11, 5, 10)[y % 6]) for y, x in sorted({(r.randrange(2, 4030), r.randrange(2, 6030)) for _ in range(n)})]

def plain(lists, mode): return {h: [entry(mode, x, y) for y, x in sorted((y, x) for x, y in lists[h])] for h in (0, 1)}
def cut(e):
    """Full HD 120: the firmware cuts the list to the picture"""
    return {h: [v + 26 - ((72 - 22) << 16) for v in e[h] if 22 <= (v >> 16 & 0x1fff) + 22 - 72 < 22 + 860] for h in e}
