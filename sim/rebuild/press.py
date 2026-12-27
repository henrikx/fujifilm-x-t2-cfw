"""Where the half-press means: the focus points are 45 pixels apart, so the subject can lie up to 22 pixels beside the one that was pressed.

Before plain surroundings the subject is what stands out of them nearest to the press (blob.py decides whether it does). Before others it is
something small with clearly more fine detail than there is on every side of it, or a tone unlike that on every side. If there is neither, the press stays where it is: on a larger
subject, whose parts are not taken for a small one, as they have detail beside them. Integers.
"""
import numpy as np
import blob, cost
from blob import CELL

REACH = 11                          # samples of the 320 wide picture: half the distance of two focus points
AROUND = 12                         # samples: half size of the surroundings a sample is compared with
LARGEST = 12                        # and this is the largest half size of a spot beside the press: on a larger one the press lies
TRIES = 2                           # places that are looked at more closely
ROUGH = 100                         # of 256 of the spot's difference: in more uneven surroundings than this a spot is chance
BUSY = 32                           # of 16: so much more fine detail in a small subject than in the most detailed place beside it
SMALL = 3, 4, 5, 6, 8               # its half sizes, samples
MIDDLE, LESS = 10, 25               # the same for one of 40 pixels, which is only centred by it: it has a look of its own
TONED = 2, 6                     # half sizes of what is known by its tone, samples
PRESSED = 4                         # samples: so near is on it
UNLIKE = 6                          # times what three quarters of the places around differ at the most from what is beside them
GRAIN = 9                           # and this is added to both: noise
CENTRED = 16                        # samples. Up to this half size the middle of a spot is meant, wherever on it the press is

def spot(pyramid, x, y):
    """(Blob, x, y, Grain or None): the spot at the press or nearest to it, and the place that is meant. Blob.r = 0: there is none."""
    here = blob.Blob(pyramid, x, y)
    ops = here.ops
    if here.r and max(abs(here.dx), abs(here.dy)) <= (here.r // 2 + 1) * CELL and here.rough <= ROUGH or here.r > CENTRED:
        return *centred(here, x, y), None
    best = grain = None
    places, spent = stands_out(pyramid, x, y)
    ops += spent
    for u, v in places:
        b = blob.Blob(pyramid, u, v, LARGEST)
        ops += b.ops
        if b.r and b.rough <= ROUGH:
            u, v = u + b.dx, v + b.dy
            away = max(abs(u - x), abs(v - y)) - b.r * CELL // 2
            if away <= (REACH + 1) * CELL and (best is None or away < best[0]):
                b.dx = b.dy = 0
                best = away, b, u, v
    if best:
        b, u, v = best[1:]
    elif here.r and here.rough <= ROUGH:
        b, u, v = centred(here, x, y)
    else:
        b, u, v = here, x, y
        grain = Grain(pyramid, x, y)
        ops += grain.ops
        if grain.r:
            b.r = 0
            away, same = max(abs(x - grain.x), abs(y - grain.y)), 5 * grain.detail(x, y) >= 4 * grain.detail(grain.x, grain.y)
            if away <= max(grain.r * CELL * 3 // 4, same * PRESSED * CELL):       # pressed on it: that place on it is meant
                grain.dx, grain.dy = x - grain.x, y - grain.y
            u, v = grain.x + grain.dx, grain.y + grain.dy
            if grain.r == MIDDLE:
                if 2 * grain.detail(x, y) >= 3 * grain.detail(u, v):    # the press is not on the ground beside it, but on something of its own
                    u, v = x, y
                grain = None
        else:
            u, v, spent = unlike(pyramid, x, y)
            ops += spent
    b.ops = ops
    return b, u, v, grain if grain and grain.r else None

def centred(b, x, y):
    if 0 < b.r <= CENTRED:
        x, y, b.dx, b.dy = x + b.dx, y + b.dy, 0, 0
    return b, x, y

def window(pyramid, x, y, n):
    """(samples, their columns, their rows, distance from the press) of the 320 wide picture within n of the press."""
    a, b = pyramid.rows[320]
    p, q = pyramid.cols[320]
    i, j = x // CELL, y // CELL
    l, t = min(max(i - n, p), q), min(max(j - n, a), b)
    r, u = max(min(i + n + 1, q), l), max(min(j + n + 1, b), t)
    jj, ii = np.mgrid[t:u, l:r]
    return pyramid.level[320][t:u, l:r].astype(np.int32), ii, jj, np.maximum(np.abs(ii - i), np.abs(jj - j))

class Grain:
    """A small subject that is known by having more fine detail than there is on every side of it. A blur takes it from both alike."""

    def __init__(s, pyramid, x, y):
        """s.r is 0 if there is none near the press; else it is at s.x, s.y."""
        s.r, s.ops, s.usual = 0, 0, BUSY - 1
        s.sums, s.left, s.top = np.zeros((1, 1), int), 0, 0
        s.dx = s.dy = 0                         # from its middle to the place that is followed
        for r, (more, u, v) in zip(SMALL, s.compare(pyramid, x, y, REACH, SMALL)):
            if more > s.usual:
                s.r, s.usual, s.x, s.y = r, more, u, v
        if not s.r:
            more, u, v = s.compare(pyramid, x, y, REACH, (MIDDLE,))[0]
            if more >= LESS:
                s.r, s.usual, s.x, s.y = MIDDLE, more, u, v

    def compare(s, pyramid, x, y, reach, sizes, price=0):
        """Per half size: how much more fine detail there is than beside it, of 16, where within reach that is most, and this place. price:
        so many of 256 less at the end of the reach."""
        img, ii, jj, away = window(pyramid, x, y, reach + 4 * sizes[-1] + 3)
        if min(img.shape[:2]) < 2 * sizes[-1]:
            return [(0, x, y)] * len(sizes)
        fine, out = np.zeros(img.shape[:2], np.int32), []
        for k in range(3):
            v, m = blob.boxes(blob.sums(img[..., k]), 1)
            fine += np.abs(img[..., k] * 9 - v * 9 // m).astype(np.int32)
        c = blob.sums(fine)
        s.sums, s.left, s.top = c, int(ii[0, 0]), int(jj[0, 0])
        s.ops += (3 * (cost.RUNNING + cost.BOX) + cost.RUNNING) * fine.size
        for r in sizes:
            v, m = blob.boxes(c, r)
            v, d = v // m + GRAIN, 2 * r + 2
            p, (h, w) = np.pad(v, d, 'edge'), v.shape
            around = np.max([p[d + a * d:d + a * d + h, d + b * d:d + b * d + w] for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b], 0)
            more = v * 16 // around
            worth = np.where(away <= reach, more * (256 - away * price // reach), -1)
            s.ops += (cost.BOX + 8 * 2) * fine.size
            q = np.unravel_index(worth.argmax(), worth.shape)
            out.append((int(more[q]), int(ii[q]) * CELL + blob.SUB, int(jj[q]) * CELL + blob.SUB))
        return out

    def detail(s, x, y):
        """How much fine detail there is in the 5 x 5 samples around (x, y), near the press."""
        (h, w), i, j = s.sums.shape, x // CELL - s.left, y // CELL - s.top
        t, b, l, q = max(j - 2, 0), min(j + 3, h - 1), max(i - 2, 0), min(i + 3, w - 1)
        return int(s.sums[b, q] - s.sums[t, q] - s.sums[b, l] + s.sums[t, l]) * 16 // max((b - t) * (q - l), 1) + 1

    def find(s, pyramid, x, y, reach, least=5):
        """The place within reach samples of (x, y) that has it, the nearer the better, or None. least: of 8 of the usual."""
        more, u, v = s.compare(pyramid, x - s.dx, y - s.dy, reach, (s.r,), 96)[0]
        return (u + s.dx, v + s.dy) if 8 * more >= least * s.usual else None

def unlike(pyramid, x, y):
    """(x, y, cost) of the place near the press whose tone is most unlike that on each of its eight sides, against what is usual there: a flower,
    a sign, a bird on the grass. The press itself if nothing is."""
    img, ii, jj, away = window(pyramid, x, y, REACH + 3 * TONED[-1] + 3)
    if min(img.shape[:2]) < 4 * TONED[-1]:
        return x, y, 0
    c, best, ops = [blob.sums(img[..., k]) for k in range(3)], None, 3 * cost.RUNNING * img[..., 0].size
    for r in TONED:
        d, m = 2 * r + 1, np.array([v * 16 // n for v, n in (blob.boxes(a, r) for a in c)])
        h, w = m.shape[1:]
        p = np.pad(m, ((0, 0), (d, d), (d, d)), 'edge')
        least = np.min([np.abs(m - p[:, d + a * d:d + a * d + h, d + b * d:d + b * d + w]).sum(0) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b], 0)
        near = least[away <= REACH + TONED[-1]]                     # only these are compared
        ops += 3 * (cost.BOX * least.size + 8 * cost.PLAIN * near.size)
        usual = int(np.sort(near, None)[near.size * 3 // 4]) + 32            # two levels: noise
        worth = np.where(away <= REACH, least * (5 * REACH - 2 * away) // (5 * REACH), -1)
        q = np.unravel_index(worth.argmax(), worth.shape)
        here = np.where(away <= PRESSED, worth, -1)
        k = np.unravel_index(here.argmax(), here.shape)
        q = k if 8 * here[k] >= 5 * worth[q] else q                 # pressed on something of that kind: that one is meant
        if best is None or int(worth[q]) * best[1] > best[0] * usual:
            best = int(worth[q]), usual, int(least[q]), int(ii[q]), int(jj[q])
    _, usual, least, i, j = best
    return (i * CELL + blob.SUB, j * CELL + blob.SUB, ops) if least >= UNLIKE * usual else (x, y, ops)

def stands_out(pyramid, x, y):
    """The places near the press that differ most from their surroundings, the best first, and what it cost."""
    img, ii, jj, away = window(pyramid, x, y, REACH + AROUND + 2)
    if not img.size:
        return [], 0
    d = np.zeros(img.shape[:2], np.int32)
    for k in range(3):
        c = blob.sums(img[..., k])
        (v, m), (w, o) = blob.boxes(c, AROUND), blob.boxes(c, 1)
        d += np.abs(w * 16 // o - v * 16 // m).astype(np.int32)     # three samples wide, against the noise
    ops = 3 * (cost.RUNNING + 2 * cost.BOX) * d.size
    out, usual = [], int(d.sum()) // d.size
    d = np.where(away <= REACH, d, -1)
    for _ in range(TRIES):
        q, p = np.unravel_index(d.argmax(), d.shape)
        if d[q, p] < max(16 * blob.FAINT // 2, 5 * usual // 2):          # too uneven all around for a spot
            break
        out.append((int(ii[q, p]) * CELL + blob.SUB, int(jj[q, p]) * CELL + blob.SUB))
        d[max(q - 4, 0):q + 5, max(p - 4, 0):p + 5] = -1
    return out, ops
