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
AFTER_BLUR = True       # the rest of these, as built with AFTER_BLUR=1 (ultratrack/follow/link.sh). False: as before 2026-12-27, for the builds without room for it
SOFT, CLEAR = 5, 7      # / 8 of the detail of the last look that was surely sharp: a picture with less is behind a blur. No look is taken from it: in a blur any size fits, and that look would fit from then on. With more than CLEAR it surely isn't
OFF = 5                 # depths of field from the last reading to where the lens is: from there on it is blurred. In focus it is within 3. With 10 the search came 3 s later in the closed loop
ALIKE = 80              # with this it can be made green (anchor.py)
LONG = 240              # frames in which nothing fits until a look is taken from such a picture too: the subject itself has less by now
SIZES = 60, 64, 68      # / 64 of what the distance says, tried after a blur if nothing fits,
PLACES, APART = 7, 5    # in so many places across and down, so many samples from one to the next: a row of them in a frame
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
        s.full = 1, 1                                   # detail and mean of the last look taken from a clear picture
        s.soft = 0                                      # the picture of now: 1 a little, 2 behind a blur
        s.behind = s.again = False                      # there was such a one since the look last fitted a clear one; it has fitted ever since that, or since a search
        s.near, s.heard, s.reads = 0, 0, 0                          # how near it would be as large as at the press, by the distance read just after the look; the readings before that; those until now
        s.lens_off = False                              # so far that a picture with less detail is blurred; else it has less by itself: another side of it, or other light
        s.tried, s.found = 0, (NOTHING, 0, 0, 0)        # the frame of a search, from 1 on; the best of it: how unlike, the size, how far from the place

    def window(s, pyramid, x, y, size):
        """The picture around (x, y), 1/16 pixel, as if it were so large."""
        wide = s.base * size // s.taken                 # between two samples, 1/256 pixel
        k = 0
        while k < 3 and max(wide, s.base) > FINER << k:         # never finer than the look was: that alone made any smaller size unlike it
            k += 1
        if AFTER_BLUR and k and 8 * wide <= 5 * s.base:                # but if so much smaller, only after a blur, the next finer one is what the look was
            k -= 1
        w = 320 >> k
        c = anchor.cut(pyramid.level[w][..., :1], w, CROP, x, y, pyramid.rows[w], pyramid.cols[w])[..., 0].astype(np.int32)
        return read(c, WIDE, HIGH, min(wide >> 1 + k, 440))

    def look(s, pyramid, x, y):
        long = s.missed >= LONG
        s.base, s.taken, s.detail, s.missed = min(max(512 * s.total // ONE, 384), 2048), s.total, 0, 0
        s.off, s.behind, s.near, s.heard = (0, 0), False, 0, s.reads * AFTER_BLUR
        r = s.window(pyramid, x, y, s.total)[REACH:-REACH]
        mean = int(r.sum()) // r.size
        detail = int(abs(r - mean).sum())
        if detail >= CONTRAST * r.size:
            if AFTER_BLUR and (not s.soft or long):
                s.full = detail, mean
            s.kept, s.mean, s.detail = r, mean, detail

    def unlike(s, w):
        r = w[REACH:-REACH]
        mean = int(r.sum()) // r.size
        detail = int(abs(r - mean).sum())
        s.soft = AFTER_BLUR and s.lens_off and sum(8 * detail * s.full[1] <= v * s.full[0] * mean for v in (SOFT, CLEAR))          # of the light there is
        if detail < SHOWS * r.size:
            return NOTHING, 0, 0
        look = np.clip(mean + ((s.kept - s.mean) * (detail * 256 // s.detail) >> 8), 0, 255)
        level = detail // 32 + H * WIDE // 16
        d = np.abs(np.lib.stride_tricks.sliding_window_view(w, (H, W)) - look[:, REACH:-REACH])
        d = np.minimum(d.reshape(*d.shape[:2], H // 4, 4, W // 8, 8).sum((3, 5)), 2 * level).sum((2, 3))
        k = int(d.argmin())
        return int(d.min()) * 8 // level, k % (2 * REACH + 1) - REACH, k // (2 * REACH + 1) - REACH         # how far it is from the middle, samples

    def search(s, pyramid, x, y, seen, near):
        """After a blur nothing fits: it has become larger or smaller behind it, where any size fits, and the place has slipped. Its distance is known again."""
        k, s.tried, s.missed = s.tried - 1, s.tried + 1, s.missed + 1
        size = min(max(near * ONE // s.near, LEAST), MOST) * SIZES[k // PLACES] >> 6
        wide = s.base * size // s.taken
        for i in range(PLACES):
            a, b = ((v - PLACES // 2) * APART * wide >> 4 for v in (i, k % PLACES))
            c, u, v = s.unlike(s.window(pyramid, x + a, y + b, size))
            if c < s.found[0]:
                s.found = c, size, a + (u * wide >> 4), b + (v * wide >> 4)
        if s.tried > PLACES * len(SIZES):
            if s.found[0] <= UNLIKE:                    # from here on this one, if it could be the subject
                _, s.total, *s.off = s.found
                s.missed = s.rate = s.wants = 0
                s.again = True
            elif seen and s.missed >= (LONG if s.soft else PATIENCE):
                s.look(pyramid, x, y)
            s.tried, s.found = 0, (NOTHING, 0, 0, 0)
        return False

    def step(s, pyramid, time, x, y, seen, small=False, reads=0, near=0, off=False):
        """After each frame. seen: the subject is surely at (x, y); small: it is less than most of the look; near: the last of so many readings of its distance, larger is nearer, 0 at infinity; off: the lens is not there. True: the size fits."""
        dt = 0 if s.time is None else min(time - s.time, 100)
        s.time, s.fits, s.reads, s.lens_off = time, False, reads, off and s.near > 0            # by a reading since the look: one from an earlier press says nothing
        if not s.detail:
            if seen:
                s.look(pyramid, x, y)
            return False
        px, py, x, y = x, y, x + s.off[0], y + s.off[1] # the look has its own middle, which the place may wander about
        if s.tried:
            return s.search(pyramid, px, py, seen, near)
        middle = s.total + (s.total * (s.rate * dt // 16) >> 12)
        sizes = [middle + (middle * k >> 8) for k in TRIED]
        found = [s.unlike(s.window(pyramid, x, y, v)) for v in sizes]
        costs = [f[0] for f in found]
        best = min(range(len(TRIED)), key=lambda i: (costs[i], abs(i - 2)))
        s.cost, same = costs[best], s.unlike(s.window(pyramid, x, y, s.total))
        s.behind |= s.soft > 0
        if AFTER_BLUR and not s.near and reads != s.heard and s.soft < 2:
            s.near = max(near, 0) * ONE // s.total
        if s.cost > (CLEARLY if small else UNLIKE):
            s.again = False
            s.rate = s.rate * 3 // 4
            s.missed, s.steady = s.missed + 1, 0
            if s.behind and s.soft < 2 and s.near > 0 and near > 0:
                s.tried = 1                             # from the next frame on
            elif seen and s.missed >= (LONG if s.soft else PATIENCE):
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
        if s.behind and not s.soft and s.steady >= PATIENCE and s.cost <= ALIKE:
            s.again, s.behind = True, False
        if s.soft > 1:
            s.off = tuple(min(max(o, -(wide // 2)), wide // 2) for o in s.off)
        elif (seen or not AFTER_BLUR) and max(map(abs, s.off)) > 8 * wide >> 4:        # the place is somewhere else by now
            s.detail = s.steady = 0
            return False
        if dt:
            s.rate = min(max(s.rate + ((new - s.total) * ONE // s.total * 16 // dt - s.rate) // 2, -FASTEST), FASTEST)
        s.total, s.fits, s.steady = new, True, s.steady + 1
        if seen and s.soft < 2 and not 2 * s.taken < 3 * s.total < 9 * s.taken // 2:
            s.look(pyramid, px, py)
        return True
