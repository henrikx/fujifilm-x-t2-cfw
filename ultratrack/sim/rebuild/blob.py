"""The subject as a spot that stands out from plain surroundings: a bird in the sky, a plain thing before a plain wall.

A bird flaps, so its picture is a new one in every frame and its patches are mostly sky. What stays is
that something of its tone is there and nothing else around it. Each sample of the 320 wide picture is compared with the mean of its
surroundings; how far it lies from that towards the subject's own tone is its weight, 0..256. The subject is a box full of weight with
empty surroundings. If the surroundings are not empty (leaves, a wall with detail), this says nothing and anchor.py compares looks.
Only differences from the surroundings count, so a change of light takes nothing away. Integers; positions 1/16 pixel of 640.
"""
import dataclasses
import numpy as np
import cost

SUB = 16
CELL = 2 * SUB                      # a sample of the 320 wide picture
SIZES = 3, 4, 6, 8, 12, 16, 24, 32      # half size of the box, samples
FAINT = 10                          # levels (Y + Cb + Cr) the subject has to differ by at the least
PART = 64                           # of 256: weight starts at a quarter of the subject's difference
PLAIN = 24                          # of 256 of the subject's difference: how uneven plain surroundings may be, or half more than at the press
RING = 96                           # of 256: at most this much of the box's weight may lie around it
LARGE = 12                          # samples. A larger subject has enough of a look of its own, so it is a spot only if
ALIKE = 205                         # of 256: its samples differ from the surroundings in the same way
UNEVEN = 128                        # and those are not too uneven
MANY = 6                            # a subject of several tones has to differ by this many times FAINT somewhere
LEAST, MOST = 90, 512               # of 256 of the usual weight: what is still the subject

SPREAD = 4                          # times as much of it at the most from one frame to the next, with the wings spread
FADED = 32                          # and what is enough close to where it is expected
SURE = 3                            # another spot like the subject counts from this many sightings on, before that it can be a leaf
MATE_FOR = 1000                     # ms that another spot like the subject is remembered
ODD = RING                          # so much around another spot: no bird, a branch perhaps
BEYOND = 24                         # samples beyond the reach that are looked at for the others
AWAY_FOR = 400                      # and so long if it is not in the way: then it should have been seen
MATES = 6                           # so many at the most
PLACES = 5                          # spots that are looked at in a frame, the subject among them
MATCHED = 64                        # of 256: so much it counts for a place that one of the others is where it should be, seen from there

FLOCK = True                        # several others are remembered, and its size and tone follow a bird that turns (ultratrack/docs/birds.md), as built with FLOCK=1 (ultratrack/follow/link.sh).
                                    # False: as before 2026-12-28, for the builds without room for it

@dataclasses.dataclass
class Mate:
    """Another spot like the subject, seen from it, so that the camera's movement does not matter: 1/16 pixel, and per 1024 ms."""
    x: int
    y: int
    time: int
    vx: int = 0
    vy: int = 0
    count: int = 1                  # how often it was where it should be
    mass: int = 0

    def at(s, time):
        t = time - s.time
        return s.x + s.vx * t // 1024, s.y + s.vy * t // 1024

@dataclasses.dataclass
class Spot:
    x: int                          # centre of the weight, 1/16 pixel
    y: int
    mass: int
    ring: int                       # weight around it, 256 = as much as in it
    core: tuple = None              # centre of what is thick in it: the body, that stays while the wings beat
    merged: bool = False            # with another one: its weight says nothing about the subject

def sums(a):
    """Running sums in both directions, one row and column of zeros first."""
    return np.pad(a.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))

def boxes(c, r):
    """Sum of the (2r+1)^2 samples around every sample, cut off at the edges, and how many there are."""
    h, w = c.shape[0] - 1, c.shape[1] - 1
    t, b = np.maximum(np.arange(h) - r, 0), np.minimum(np.arange(h) + r + 1, h)
    l, q = np.maximum(np.arange(w) - r, 0), np.minimum(np.arange(w) + r + 1, w)
    return c[b][:, q] - c[t][:, q] - c[b][:, l] + c[t][:, l], (b - t)[:, None] * (q - l)

def part(box, x, y, reach):
    """The samples of a window (samples, left, top) within `reach` of (x, y)."""
    i, j = x // CELL - box[1], y // CELL - box[2]
    return np.s_[max(j - reach, 0):max(j + reach + 1, 0), max(i - reach, 0):max(i + reach + 1, 0)]

class Blob:
    time = 0                            # of the frame, set before find
    lit = 4096                          # the light against that in which the tones were learned, 1/4096; set before Tones.find
    rich = False                        # there is detail all over the picture; set before find
    mate = None                         # the one other that is remembered if not FLOCK
    every = 0                           # the subject has several tones: how much it differs, whichever way

    def __init__(s, pyramid, x, y, most=SIZES[-1]):
        """s.r is 0 if the subject at (x, y) does not stand out from plain surroundings. most: its largest half size."""
        s.r, s.ops, s.rough, s.even, s.mates = 0, 0, None, False, []
        s.mass = s.tone = None
        seen, s.several = {}, False
        for tones in (True, False):
            s.start(pyramid, x, y, tones, seen, most)
            if s.r or not s.several:
                break

    def start(s, pyramid, x, y, tones, seen, most):
        """tones: it may have several. seen: the surroundings that are worked out already."""
        for r in SIZES[:SIZES.index(most) + 1]:
            if r not in seen:
                box = s.window(pyramid, x, y, 5 * r)
                c = part(box, x, y, 7 * r // 2 if r < 16 else 3 * r)          # for the large ones the most that a frame can cost counts
                seen[r] = box, c, s.around(box[0], 3 * r, c)
            box, c, around = seen[r]
            j, i = (y // CELL - box[2]), (x // CELL - box[1])
            if not (2 <= j < box[0].shape[0] - 2 and 2 <= i < box[0].shape[1] - 2):
                break
            d = (box[0] - around)[j - 2:j + 3, i - 2:i + 3].reshape(-1, 3)
            strong = np.abs(d).sum(1)
            tone = (d * strong[:, None]).sum(0) // max(int(strong.sum()), 1)        # the samples that differ most say what it is
            if np.abs(tone).sum() < FAINT:
                continue
            s.tone, s.r, s.every = tone, r, 0
            w = s.weight(box[0], around, c)
            spot = s.settle(w, box[1], box[2], x, y)
            if tones and not s.whole(box, around, w, r, j, i):          # dark wings and a light belly: everything that is not sky counts
                w = s.weight(box[0], around, c)
                spot = s.settle(w, box[1], box[2], x, y)
            if spot and spot.ring <= RING // 2 and max(abs(spot.x - x), abs(spot.y - y)) <= (r + 2) * CELL:
                s.even = s.alike(box, around, spot) >= ALIKE
                s.body(w, box[1], box[2], spot, x, y)
                s.mass, s.dx, s.dy = spot.mass, spot.core[0] - x, spot.core[1] - y
                s.rough = max(PLAIN, s.uneven(box, around, spot) * 3 // 2)
                if r > LARGE and (not s.even or s.rough > UNEVEN) and not (s.every and s.rough <= UNEVEN // 2):
                    break
                s.least = r                     # it was seen like that: smaller it only shows less of itself
                return
        s.r = 0

    def whole(s, box, around, w, r, j, i):
        """Is what this tone covers all that stands out around the middle of the box? If not, s.every is set."""
        d = np.abs(box[0] - around).sum(2)
        m = np.s_[max(j - r, 0):j + r + 1, max(i - r, 0):i + r + 1]
        d, w = d[m], w[m]
        t = int(d.max())
        other = int(((w == 0) & (d > max(2 * FAINT, t // 6))).sum())
        if t < MANY * FAINT or 4 * other < int((w > 0).sum()):
            return True
        s.every, s.several = max(4 * FAINT, t // 4), True
        return False

    def alike(s, box, around, spot):
        i, j = spot.x // CELL - box[1], spot.y // CELL - box[2]
        d = (box[0] - around)[max(j - s.r, 0):j + s.r + 1, max(i - s.r, 0):i + s.r + 1].reshape(-1, 3)
        d = d[np.abs(d).sum(1) > FAINT]
        return int(np.abs(d.sum(0)).sum()) * 256 // max(int(np.abs(d).sum()), 1)

    def uneven(s, box, around, spot):
        """Mean difference in the surroundings of the spot, whichever way, 256 = the subject's."""
        i, j = spot.x // CELL - box[1], spot.y // CELL - box[2]
        o, m = s.r + max(s.r, 6), s.r + 1 + s.r // 2
        cut = lambda r: np.s_[max(j - r, 0):max(j + r + 1, 0), max(i - r, 0):max(i + r + 1, 0)]
        d = np.abs(box[0] - around).sum(2)
        n = d[cut(o)].size - d[cut(m)].size
        s.ops += 8 * d[cut(o)].size
        return int(d[cut(o)].sum() - d[cut(m)].sum()) * 256 // max(n * (s.every or int(np.abs(s.tone).sum())), 1)

    # -------------------------------------------------------------------------------------------------
    def window(s, pyramid, x, y, reach):
        """(samples, left, top) of the 320 wide picture within `reach` samples of (x, y)."""
        a, b = pyramid.rows[320]
        i, j = x // CELL, y // CELL
        p, q = pyramid.cols[320]
        l, r, t, u = max(i - reach, p), min(i + reach + 1, q), max(j - reach, a), min(j + reach + 1, b)
        return pyramid.level[320][min(t, u):u, min(l, r):r].astype(np.int32), l, t

    def around(s, img, r, c):
        """Mean of the surroundings of every sample in the part c, the others count as no different."""
        out = img.copy()
        for k in range(3):
            v, n = boxes(sums(img[..., k]), r)
            out[..., k][c] = (v // n)[c]
        s.ops += 3 * (cost.RUNNING * img.shape[0] * img.shape[1] + cost.BOX * out[c][..., 0].size)
        return out

    def weight(s, img, around, c):
        d = img - around
        if s.every:
            s.ops += cost.WEIGHT * d[c][..., 0].size
            return np.clip((np.abs(d).sum(2) * 256 // s.every - PART) * 256 // (256 - PART), 0, 256)
        size = max(int((s.tone * s.tone).sum()), 1)
        s.ops += cost.WEIGHT * d[c][..., 0].size
        w = np.clip(((d * s.tone).sum(2) * 256 // size - PART) * 256 // (256 - PART), 0, 256)
        return w

    def body(s, w, left, top, spot, x, y):
        """spot with its core, looked for from (x, y), where it is expected."""
        r = s.r
        if r >= 6 and (s.even or s.every) and spot.mass < 100 * (2 * r + 1) ** 2:       # a box full of it has no body, and the middle of its inside is anywhere
            if max(abs(x - spot.x), abs(y - spot.y)) > r * CELL // 2:
                x, y = spot.x, spot.y
            c = s.settle(w, left, top, x, y, max(r // 3, 2))
            if c and max(abs(c.x - spot.x), abs(c.y - spot.y)) <= r * CELL:
                spot.core = c.x, c.y
                return spot
        spot.core = spot.x, spot.y
        return spot

    def settle(s, w, left, top, x, y, small=None):
        """The centre of the weight near (x, y), found by moving the box to the centre of what is in it."""
        h, n = w.shape
        r = small or s.r
        i, j = x // CELL - left, y // CELL - top
        for _ in range(4):
            t, b, l, q = max(j - r, 0), min(j + r + 1, h), max(i - r, 0), min(i + r + 1, n)
            if t >= b or l >= q:
                return None
            part = w[t:b, l:q]
            mass = int(part.sum())
            if not mass:
                return None
            cx = int((part.sum(0) * np.arange(l, q)).sum() * 16 // mass)
            cy = int((part.sum(1) * np.arange(t, b)).sum() * 16 // mass)
            before, i, j = (i, j), (cx + 8) // 16, (cy + 8) // 16
            if before == (i, j):
                break
        if small:
            return Spot((left * 16 + cx) * 2 + SUB, (top * 16 + cy) * 2 + SUB, mass, 0)
        o = s.r + max(s.r, 6)
        whole = int(w[max(j - o, 0):j + o + 1, max(i - o, 0):i + o + 1].sum())
        return Spot((left * 16 + cx) * 2 + SUB, (top * 16 + cy) * 2 + SUB, mass, (whole - mass) * 256 // mass)

    def find(s, pyramid, x, y, reach, *also):
        """The subject within `reach` samples of the place (x, y) where it is expected, or None. also: another such place."""
        if not s.r:
            return None
        x, y = x + s.dx, y + s.dy
        own = FLOCK and type(s) is Blob and s.sky()
        beyond = BEYOND if own else 0
        u, v = (also[0] + s.dx, also[1] + s.dy) if also else (x, y)
        far = lambda i, j: np.minimum(np.maximum(np.abs(i - x), np.abs(j - y)), np.maximum(np.abs(i - u), np.abs(j - v)))
        wide = reach + beyond + 3 * s.r + max(abs(x - u), abs(y - v)) // 2 // CELL
        img, left, top = s.window(pyramid, (x + u) // 2, (y + v) // 2, wide + s.r)
        if min(img.shape[:2]) < 2 * s.r:
            return None
        c = part((img, left, top), (x + u) // 2, (y + v) // 2, wide)
        around = s.around(img, 3 * s.r, c)
        w = s.weight(img, around, c)
        full, _ = boxes(sums(w), s.r)
        s.ops += (cost.RUNNING + cost.BOX + cost.PLACE // 2) * w[c].size
        i, j = (np.arange(w.shape[1]) + left) * CELL + SUB, (np.arange(w.shape[0]) + top) * CELL + SUB
        away = far(i[None], j[:, None]) // CELL
        good = np.minimum(full * 256 // s.mass, 256)
        price = good - away * 128 // max(reach, 1)
        price[away > reach] = -1000
        if own:                                 # the others are of use beyond its reach too: they say where it is after a jolt
            price = np.where(away > reach + BEYOND, -1000, good - away * 128 // max(reach, 1))
            good = np.where(away <= s.r + 2, good * LEAST // FADED, good)       # from the edge there is little of it: enough where it is expected
        best = []
        for _ in range(PLACES if own else 2):
            k = np.unravel_index(price.argmax(), price.shape)
            if price[k] <= -1000 or good[k] < LEAST:
                break
            spot = s.settle(w, left, top, int(i[k[1]]), int(j[k[0]]))
            if spot and (not FLOCK or all(max(abs(spot.x - b.x), abs(spot.y - b.y)) > s.r * CELL for b in best)):
                best.append(spot)
            m = 2 * s.r + 2
            price[max(k[0] - m, 0):k[0] + m + 1, max(k[1] - m, 0):k[1] + m + 1] = -1000
        if not best:
            return None
        if not FLOCK:
            return s.pair(best, img, around, w, left, top, far, x, y)
        return s.among(best, img, around, w, c, left, top, far, reach, x, y) if own else s.only(best, img, around, w, left, top, far, x, y)

    def pair(s, best, img, around, w, left, top, far, x, y):
        """As before 2026-12-28: one of at most two places; one other like the subject is known."""
        a, own = best[0], type(s) is Blob
        known = s.mate if own and s.mate and s.mate.count >= SURE and s.time - s.mate.time <= MATE_FOR else None
        clean = lambda c, more=1: c.ring <= RING * more and LEAST * s.mass <= 256 * c.mass <= MOST * s.mass
        if not known and not clean(a):
            return None
        if len(best) > 1:                       # two of them: the one from which the other is where it should be by now,
            p, q = best
            i = None
            if known:
                (mx, my), dx, dy = known.at(s.time), q.x - p.x, q.y - p.y
                e = max(abs(dx - mx), abs(dy - my)), max(abs(dx + mx), abs(dy + my))
                i = int(e[1] < e[0]) if 2 * min(e) < max(e) else None
            if i is None:                       # or the nearer one, if it is clearly nearer
                near = [far(b.x, b.y) for b in best]
                if min(near) * 2 > max(near):
                    return None
                i = int(near[1] < near[0])
            a, b = best[i], best[1 - i]
            if own and 2 * b.mass >= a.mass:    # it does not count as unevenness of the surroundings, unless the two are one
                apart = max(abs(a.x - b.x), abs(a.y - b.y)) > (2 * s.r + 1) * CELL
                if apart and known:
                    m = part((None, left, top), b.x, b.y, s.r + 1)
                    img[m], w[m] = around[m], 0
                    a = s.settle(w, left, top, a.x, a.y) or a
                if apart or known:              # what is closer can be its own wing
                    s.met_before(b.x - a.x, b.y - a.y)
        one = known is not None and max(map(abs, known.at(s.time))) <= (3 * s.r + 2) * CELL and len(best) == 1        # the two are one now
        if known and not clean(a, 1 + one):
            return None
        if s.rough is not None and not one and s.uneven((img, left, top), around, a) > s.rough:
            return None
        return s.body(w, left, top, a, x, y)

    def met_before(s, x, y):
        """The other spot is here, seen from the subject."""
        m = s.mate
        if not m or s.time - m.time > MATE_FOR or max(abs(v - w) for v, w in zip(m.at(s.time), (x, y))) > (2 * s.r + 2) * CELL:
            s.mate = Mate(x, y, s.time)
            return
        dt, (ex, ey) = max(s.time - m.time, 1), (v - w for v, w in zip((x, y), m.at(s.time)))
        px, py = m.at(s.time)
        s.mate = Mate(px + ex // 2, py + ey // 2, s.time, m.vx + ex * 128 // dt, m.vy + ey * 128 // dt, m.count + 1)

    def clean(s, a):
        return a.ring <= RING and LEAST * s.mass <= 256 * a.mass <= MOST * s.mass

    def only(s, best, img, around, w, left, top, far, x, y):
        """One of at most two places by its tones: the nearer one, if it is clearly nearer."""
        a = best[0]
        if not s.clean(a):
            return None
        if len(best) > 1:
            near = [far(b.x, b.y) for b in best]
            if min(near) * 2 > max(near):
                return None
            a = best[int(near[1] < near[0])]
            if not s.clean(a):
                return None
        if s.rough is not None and s.uneven((img, left, top), around, a) > s.rough:
            return None
        return s.body(w, left, top, a, x, y)

    def among(s, best, img, around, w, c, left, top, far, reach, x, y):
        """Which of these spots is the subject, or None. In a flock they look alike. Where the others were, seen from it, says which it is, however the camera moved."""
        s.mates = [m for m in s.mates if s.time - m.time <= (MATE_FOR if max(map(abs, m.at(s.time))) <= (2 * s.r + 1) * CELL else AWAY_FOR)]
        known = [(m, *m.at(s.time)) for m in s.mates if m.count >= SURE]
        apart = (2 * s.r + 1) * CELL
        def worth(a):
            hits = sum(any(b is not a and max(abs(b.x - a.x - u), abs(b.y - a.y - v)) <= (s.r + 2) * CELL for b in best) for _, u, v in known)
            return min(a.mass * 256 // s.mass, 256) // 2 - far(a.x, a.y) // CELL * 128 // max(reach, 1) + MATCHED * hits, hits
        order = sorted(((*worth(a), a) for a in best if (LEAST if far(a.x, a.y) // CELL > s.r + 3 else FADED) * s.mass <= 256 * a.mass), key=lambda t: -t[0])
        order = [o for o in order if o[1] or far(o[2].x, o[2].y) // CELL <= reach or len(best) == 1 and not known]
        if any(s.clean(o[2]) for o in order):   # what is no bird is none of them, unless it is where the subject should be: then it can hide it
            order = [o for o in order if o[2].ring <= ODD or far(o[2].x, o[2].y) // CELL <= s.r + 3]
        if not order:
            return None
        a = order[0][2]
        if not order[0][1] and 2 * far(a.x, a.y) > min((far(a.x - u, a.y - v) for _, u, v in known if max(abs(u), abs(v)) > apart), default=1 << 30):
            return None                         # that is one of the others: the subject itself isn't seen
        if len(order) > 1 and order[1][1] >= order[0][1]:           # nothing but the distance says which: then one has to be clearly nearer
            b, near = order[1][2], [int(far(o[2].x, o[2].y)) for o in order[:2]]
            if max(abs(a.x - b.x), abs(a.y - b.y)) > apart and min(near) * 2 > max(near):
                return None
        seen = lambda u, v: any(b is not a and max(abs(b.x - a.x - u), abs(b.y - a.y - v)) <= (2 * s.r + 2) * CELL for b in best)
        over = [(abs(u) + abs(v), m, u, v) for m, u, v in known if max(abs(u), abs(v)) <= apart and not seen(u, v)]
        odd = any(b is not a and b.ring > ODD and 2 * b.mass > s.mass for b in best)
        if over and not odd and 256 * a.mass <= MOST * (s.mass + sum(m.mass for _, m, _, _ in over)):         # it and another one are one spot now: the path of both says where it is in it
            _, _, u, v = min(over, key=lambda t: t[0])
            other = max(a.mass - s.mass, 0) * 256 // a.mass             # so much of the weight is the other one's
            a.core, a.merged = (a.x - (u * other >> 8), a.y - (v * other >> 8)), True
            return a
        for b in best:
            if b is not a:
                m = s.met(b.x - a.x, b.y - a.y, b.mass, b.ring <= RING and max(abs(b.x - a.x), abs(b.y - a.y)) > apart)
                if m and m.count > SURE:        # it does not count as something around the subject
                    p = part((None, left, top), b.x, b.y, s.r + 1)
                    img[p], w[p] = around[p], 0
        was = s.settle(w, left, top, a.x, a.y) or a
        a = s.refit(w, left, top, was, odd)
        rough = s.rough if odd else max(s.rough, UNEVEN // 2)
        if not a and not odd and was.ring <= 2 * RING and s.uneven((img, left, top), around, was) <= rough:
            was.core, was.merged = (was.x, was.y), True         # something touches it
            return was
        if not a or s.uneven((img, left, top), around, a) > rough:
            return None
        if not s.every and s.relearn(img, around, left, top, a):
            w = s.weight(img, around, c)
            b = s.settle(w, left, top, a.x, a.y)
            if b:
                a, s.mass = b, b.mass
        return s.body(w, left, top, a, x, y)

    def refit(s, w, left, top, a, odd):
        """The spot a as large as it is now: a bird that turns shows its wings from the edge or their whole area. The first of the neighbouring sizes that holds nearly all of it, as at
        the press; else the one with the least around it. None if there is too much around all of them, or it is hardly there."""
        k, keep, best = SIZES.index(s.r), s.r, None
        others = [max(map(abs, m.at(s.time))) // CELL for m in s.mates if m.count > 1 or 2 * m.mass > 3 * s.mass]
        for r in SIZES[max(k - 1, SIZES.index(s.least)):k + 3]:
            if r > keep and (odd or any(o <= r + keep for o in others)):
                break
            s.r = r
            b = s.settle(w, left, top, a.x, a.y)
            if b and b.ring <= RING and FADED * s.mass <= 256 * b.mass and (r <= keep or b.mass <= SPREAD * s.mass) and (r == s.least or b.mass >= 8 * (2 * r + 1) ** 2) and max(abs(b.x - a.x), abs(b.y - a.y)) <= r * CELL and (not best or b.ring < best[1].ring):
                best = r, b
                if b.ring <= RING // 2:
                    break
        s.r = keep
        if not best:
            return None
        if best[0] != s.r:
            s.r, s.mass = best[0], best[1].mass
        return best[1]

    def relearn(s, img, around, left, top, a):
        """A bird shows its dark side and its light one by turns. What differs most from the sky at the spot, and close to it, says what it is now."""
        i, j, m = a.x // CELL - left, a.y // CELL - top, s.r + 2
        d = (img - around)[max(j - m, 0):j + m + 1, max(i - m, 0):i + m + 1].reshape(-1, 3)
        strong = np.abs(d).sum(1)
        strong = np.where(2 * strong >= strong.max(), strong, 0)
        new = (d * strong[:, None]).sum(0) // max(int(strong.sum()), 1)
        s.ops += 12 * strong.size
        old, now = int(np.abs(s.tone).sum()), int(np.abs(new).sum())
        if now < FAINT:
            return
        if (new * s.tone).sum() > 0:
            s.tone = s.tone + (new - s.tone) // 8
        elif 2 * now >= 3 * old:
            s.tone = new
            return True

    def sky(s):
        """Is there nothing but sky in the picture, and birds?"""
        return not s.rich

    def flock(s):
        """Is there another one like the subject near it?"""
        return s.sky() and any(m.count >= SURE and s.time - m.time <= MATE_FOR for m in s.mates)

    def met(s, x, y, mass, apart):
        """Another spot is here, seen from the subject. Which of the others that is, or None. apart: it is not a part of the subject."""
        near = [(max(abs(x - u), abs(y - v)), k) for k, (u, v) in enumerate(m.at(s.time) for m in s.mates)]
        far, k = min(near, default=(1 << 30, 0))
        if far > (2 * s.r + 2) * CELL:
            if apart:                           # what is closer can be its own wing
                if len(s.mates) == MATES:
                    s.mates.remove(min(s.mates, key=lambda m: (m.count, m.time)))
                s.mates.append(Mate(x, y, s.time, mass=mass))
            return None
        m = s.mates[k]
        dt, (px, py) = max(s.time - m.time, 1), m.at(s.time)
        ex, ey = x - px, y - py
        quick = {1: 1024, 2: 512, 3: 256}.get(m.count, 128) if max(abs(x), abs(y)) > (2 * s.r + 3) * CELL else 128     # when they touch, each pulls at the other's middle
        s.mates[k] = Mate(px + ex // 2, py + ey // 2, s.time, m.vx + ex * quick // dt, m.vy + ey * quick // dt, m.count + 1, m.mass + (mass - m.mass) // 4)
        return s.mates[k]

    def there(s, pyramid, x, y):
        """Is anything of the subject's tone at this place of the subject?"""
        img, left, top = s.window(pyramid, x + s.dx, y + s.dy, 4 * s.r)
        if min(img.shape[:2]) < s.r:
            return False
        c = part((img, left, top), x + s.dx, y + s.dy, 3 * s.r)
        w = s.weight(img, s.around(img, 3 * s.r, c), c)
        i, j = (x + s.dx) // CELL - left, (y + s.dy) // CELL - top
        mass = int(w[max(j - s.r, 0):max(j + s.r + 1, 0), max(i - s.r, 0):max(i + s.r + 1, 0)].sum())
        return mass * 256 >= LEAST * s.mass

    def took(s, spot):
        """It was the subject: its size changes slowly."""
        if spot.merged:
            return
        s.mass += (spot.mass - s.mass) // (4 if FLOCK and type(s) is Blob and s.sky() else 16)

    def place(s, spot):
        return spot.core[0] - s.dx, spot.core[1] - s.dy

class Tones(Blob):
    """The same before surroundings that are not plain: the weight of a sample says how much more often its brightness and colour
    occur in the subject than around it. The surroundings are counted anew all the time, the subject slowly."""
    BINS = 16, 8, 8                 # brightness in steps of 16, colours in steps of 4 around grey, the rest in the outer steps
    EACH = 1 << 12                  # a full count

    def __init__(s, pyramid, x, y, blob):
        """blob: if the subject is a spot before plain surroundings, its samples are known."""
        s.r, s.ops, s.mass, s.rough, s.even, s.mates = 0, 0, None, None, blob.even, []
        if blob.r:
            box = s.window(pyramid, x, y, 5 * blob.r)
            w, k = blob.weight(box[0], blob.around(box[0], 3 * blob.r, np.s_[:, :]), np.s_[:, :]), s.number(box[0])
            inside = s.mask(k.shape, box, x + blob.dx, y + blob.dy, blob.r)
            s.own, s.other = s.count(k[inside & (w >= 128)]), s.count(k[~inside & (w < 128)])
            s.r, s.table = blob.r, s.weights()
            spot = s.settle(s.table[k], box[1], box[2], x + blob.dx, y + blob.dy)
            if spot:
                s.mass, s.dx, s.dy = spot.mass, blob.dx, blob.dy
            else:
                s.r = 0
            return
        for r in SIZES[1:SIZES.index(LARGE) + 1]:
            box = s.window(pyramid, x, y, 3 * r + 6)
            k = s.number(box[0])
            inside = s.mask(k.shape, box, x, y, r)
            near = s.mask(k.shape, box, x, y, 2 * r + 6) & ~s.mask(k.shape, box, x, y, r + 1 + r // 4)
            if inside.sum() < 9 or near.sum() < 32:
                return
            s.own, s.other = s.count(k[inside]), s.count(k[near])
            s.r, s.table = r, None
            s.table = s.weights()
            spot = s.settle(s.table[k], box[1], box[2], x, y)
            if spot and spot.ring <= RING and spot.mass >= 48 * inside.sum() and max(abs(spot.x - x), abs(spot.y - y)) <= (r // 2 + 2) * CELL:
                s.body(s.table[k], box[1], box[2], spot, x, y)
                s.mass, s.dx, s.dy = spot.mass, spot.core[0] - x, spot.core[1] - y
                return
        s.r = 0

    @staticmethod
    def mask(shape, box, x, y, r):
        j, i = np.ogrid[:shape[0], :shape[1]]
        return (np.abs(j + box[2] - y // CELL) <= r) & (np.abs(i + box[1] - x // CELL) <= r)

    def number(s, img):
        s.ops += cost.TONE * img.shape[0] * img.shape[1]
        y = np.minimum((np.arange(16) * 16 + 8) * 4096 // s.lit, 255)[img[..., 0] >> 4]             # as bright as it was in the light in which they were learned
        return (y >> 4) * 64 + np.clip((img[..., 1] - 112) >> 2, 0, 7) * 8 + np.clip((img[..., 2] - 112) >> 2, 0, 7)

    def count(s, k):
        """How often each tone occurs, EACH in all, spread a little to the neighbouring tones."""
        s.ops += cost.COUNTED * k.size + 1024 * cost.ENTRY // 2
        h = np.bincount(k.ravel(), minlength=1024).reshape(s.BINS).astype(np.int64) * 64
        for axis in range(3):
            p = np.pad(h, [(1, 1) if a == axis else (0, 0) for a in range(3)], 'edge')
            at = lambda d: np.take(p, range(1 + d, 1 + d + h.shape[axis]), axis)
            h = (at(-1) + 2 * at(0) + at(1)) // 4
        return (h * s.EACH // max(int(h.sum()), 1)).ravel()

    def weights(s):
        a, b = s.own, s.other
        return np.where(a > 4, np.clip((a - 2 * b) * 256 // np.maximum(a + b, 1), 0, 256), 0)

    def weight(s, img, around, c):
        return s.table[s.number(img)]

    def around(s, img, r, c):
        return None

    def learn(s, pyramid, x, y, seen):
        """Count the surroundings of (x, y), and the subject there if it is seen."""
        if not s.r:
            return
        x, y = x + s.dx, y + s.dy
        box = s.window(pyramid, x, y, 2 * s.r + 6)
        if min(box[0].shape[:2]) < s.r:
            return
        k = s.number(box[0])
        near = ~s.mask(k.shape, box, x, y, s.r + 1 + s.r // 4)
        if near.sum() >= 32:
            s.other += (s.count(k[near]) - s.other) // 4
        if seen:
            w = s.table[k]
            inside = s.mask(k.shape, box, x, y, s.r) & (w > 0)
            if inside.sum() >= 9:
                s.own += (s.count(k[inside]) - s.own) // 32
        s.table = s.weights()
