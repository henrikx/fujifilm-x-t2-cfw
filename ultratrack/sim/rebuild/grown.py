"""How large the subject is against the press, frame by frame, from the picture alone: the one source of size for the square, the looks and the focus. Integers.

A look of 24 x 20 samples of the brightness is kept of what is around the followed place. Each frame the picture is read there as if it had become as large as expected by the size's
own speed, and a little more or less; the size with the least difference counts. Unlike size_signal.py the look's window grows with the subject, from 48 pixels up to eight times that, in
the reduced picture that suits; a new look is taken when it has become half as large again, and errors don't add up in between. If nothing fits, the size stays as it was.
"""
import numpy as np
import anchor

W, H, REACH = 24, 20, 2 # samples of a look, across and down; how far it is shifted
WIDE, HIGH = W + 2 * REACH, H + 2 * REACH
ONE = 4096
TRIED = -24, -12, 0, 12, 24, 48                 # / 256 larger than expected; the last one in case it has run away
GAIN = 6                # so much better than no change, and an eighth of the difference, another size has to be
TIMES = 3
MOVING = 24             # 1/4096 in 16 ms, a third a second: while it grows so fast any change counts
UNLIKE = 100            # of 240: the most difference that is the subject
CLEARLY = 40            # the same for a small spot: two birds that cross looked like a larger one, with 46 to 79
CONTRAST = 4                     # levels, the least a look needs
SHOWS = 3               # the least the picture of now needs: something plain or black that goes by looks like any look whose contrast is taken down to its own
NOTHING = 255
PATIENCE = 5            # frames in which nothing fits until a new look
LEAST, MOST = ONE // 8, 12 * ONE
FASTEST = 512           # an eighth in 16 ms
FINER = 500             # 1/256 pixel: from here on the next smaller picture; a sample of it is not more than two of the look, so it matters little where between them the place is
CROP = 50               # samples read around the place

def read(img, w, h, wide, high=None):
    """w x h bilinear samples around the middle of the crop, `wide` / 256 samples apart, and `high` / 256 down, if that is another size."""
    c = (img.shape[0] - 1) * 128
    (i, f), (j, g) = ((at >> 8, at & 255) for n, size in ((w, wide), (h, high or wide)) for at in [c + ((2 * np.arange(n) - n + 1) * size >> 1)])
    a = img[j][:, i] * (256 - f) + img[j][:, i + 1] * f
    b = img[j + 1][:, i] * (256 - f) + img[j + 1][:, i + 1] * f
    return (a * (256 - g[:, None]) + b * g[:, None]) >> 16

class Size:
    def __init__(s):
        s.total, s.rate = ONE, 0                        # against the press; its growth, 1/4096 in 16 ms, of itself
        s.detail, s.time, s.missed = 0, None, 0         # 0: no look
        s.off = 0, 0                                    # from the place to the look's middle, 1/16 pixel
        s.fits = False                                  # in this frame
        s.wants = 0                                     # frames in a row in which another size is clearly better
        s.cost = s.steady = 0                           # the difference; in how many frames in a row it has fitted

    def window(s, pyramid, x, y, size):
        """The picture around (x, y), 1/16 pixel, as if it were so large."""
        wide = s.base * size // s.taken                 # between two samples, 1/256 pixel
        k = 0
        while k < 3 and max(wide, s.base) > FINER << k:         # never finer than the look was: that alone made any smaller size unlike it
            k += 1
        w = 320 >> k
        c = anchor.cut(pyramid.level[w][..., :1], w, CROP, x, y, pyramid.rows[w], pyramid.cols[w])[..., 0].astype(np.int32)
        return read(c, WIDE, HIGH, min(wide >> 1 + k, 440))

    def look(s, pyramid, x, y):
        s.base, s.taken, s.detail, s.missed = min(max(512 * s.total // ONE, 384), 2048), s.total, 0, 0
        s.off = 0, 0
        r = s.window(pyramid, x, y, s.total)[REACH:-REACH]
        mean = int(r.sum()) // r.size
        detail = int(abs(r - mean).sum())
        if detail >= CONTRAST * r.size:
            s.kept, s.mean, s.detail = r, mean, detail

    def unlike(s, w):
        r = w[REACH:-REACH]
        mean = int(r.sum()) // r.size
        detail = int(abs(r - mean).sum())
        if detail < SHOWS * r.size:
            return NOTHING, 0, 0
        look = np.clip(mean + ((s.kept - s.mean) * (detail * 256 // s.detail) >> 8), 0, 255)
        level = detail // 32 + H * WIDE // 16
        d = np.abs(np.lib.stride_tricks.sliding_window_view(w, (H, W)) - look[:, REACH:-REACH])
        d = np.minimum(d.reshape(*d.shape[:2], H // 4, 4, W // 8, 8).sum((3, 5)), 2 * level).sum((2, 3))
        k = int(d.argmin())
        return int(d.min()) * 8 // level, k % (2 * REACH + 1) - REACH, k // (2 * REACH + 1) - REACH         # how far it is from the middle, samples

    def step(s, pyramid, time, x, y, seen, small=False):
        """After each frame. seen: the subject is surely at (x, y); small: it is less than most of the look. True: the size fits."""
        dt = 0 if s.time is None else min(time - s.time, 100)
        s.time, s.fits = time, False
        if not s.detail:
            if seen:
                s.look(pyramid, x, y)
            return False
        px, py, x, y = x, y, x + s.off[0], y + s.off[1] # the look has its own middle, which the place may wander about
        middle = s.total + (s.total * (s.rate * dt // 16) >> 12)
        sizes = [middle + (middle * k >> 8) for k in TRIED]
        found = [s.unlike(s.window(pyramid, x, y, v)) for v in sizes]
        costs = [f[0] for f in found]
        best = min(range(len(TRIED)), key=lambda i: (costs[i], abs(i - 2)))
        s.cost, same = costs[best], s.unlike(s.window(pyramid, x, y, s.total))
        if s.cost > (CLEARLY if small else UNLIKE):
            s.rate = s.rate * 3 // 4
            s.missed, s.steady = s.missed + 1, 0
            if s.missed >= PATIENCE and seen:
                s.look(pyramid, px, py)
            return False
        s.missed = 0
        clear = same[0] - s.cost >= GAIN + s.cost // 8
        s.wants = s.wants + 1 if clear else 0
        if s.rate < MOVING and (s.rate > -MOVING or best > 2) and s.wants < TIMES:      # at rest one that is clear, and three times; so also a larger one while it becomes smaller
            s.cost, new, size, shift = same[0], s.total, s.total, same[1:]
        else:
            new, size, shift = min(max(sizes[best] + (middle * 12 * (anchor.vertex(costs, best) if best < 4 else 0) >> 12), LEAST), MOST), sizes[best], found[best][1:]
        wide = s.base * size // s.taken
        s.off = tuple(o + (v * wide >> 5) for o, v in zip(s.off, shift))                # half of the way
        if max(map(abs, s.off)) > 8 * wide >> 4:        # the place is somewhere else by now
            s.detail = s.steady = 0
            return False
        if dt:
            s.rate = min(max(s.rate + ((new - s.total) * ONE // s.total * 16 // dt - s.rate) // 2, -FASTEST), FASTEST)
        s.total, s.fits, s.steady = new, True, s.steady + 1
        if seen and not 2 * s.taken < 3 * s.total < 9 * s.taken // 2:
            s.look(pyramid, px, py)
        return True
