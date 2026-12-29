"""Scene-anchored subject tracker. A prototype in integers, not firmware code.

First the movement of the whole picture, then the subject close to where that movement puts it, compared with how it
looked at the half-press and lately. When the picture does not show the subject clearly, the place follows the scene
and the state says so. Positions are 1/16 pixel of the 640x480 image, costs 1/256.
"""
import dataclasses
import numpy as np
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import blob, chase, cost, grown, press, shown

LOCKED, ANCHORED, SEARCHING = range(3)          # seen; held by the scene; not seen for a while
STATES = 'locked', 'anchored', 'searching'
SUB = 16                                        # position units per pixel
ONE = 1 << 12                                   # a brightness as before

@dataclasses.dataclass
class Tuning:
    lock_recent: int = 150      # accepted differences from the recent and the first look (256 = as unlike as chance)
    lock_first: int = 200
    far_recent: int = 150       # the same for a place the scene and the subject's own movement do not explain
    far_first: int = 165
    sure_first: int = 90        # so like the first look that the recent one, perhaps taken blurred, matters less
    clear: int = 215            # accepted if every other place is at least twice as bad: blurred, but nothing else fits
    left: int = 50              # the middle of the first look is gone if it differs by this much
    same_around: int = 15       # and what is around it by no more than this
    nothing: int = 300          # so much a place without anything like the subject costs at the most
    margin: int = 50            # and by how much it has to beat the expected place and other candidates
    prior: int = 40             # cost per doubling of the distance from the expected place beyond 8 pixels (4 per pixel below)
    change: int = 130           # above this difference from the first look for 130 ms, a second one is taken
    same: int = 14              # a gain smaller than this is no reason to leave the expected place
    slipped: int = 50           # above this one the first look is searched for beside the box now and then
    away: int = 100             # so like the first look, a place beside the box is better already if it gains
    gain: int = 30              # this much or a third
    hold: int = 250             # ms: the recent look is kept this long, so that small errors do not add up from frame to frame,
    hurry: int = 45             # unless it fits worse than this already
    calm: int = 4               # or the picture moves by more pixels per frame
    renew: int = 110            # the recent look is replaced below this difference
    search_after: int = 250     # ms without the subject
    blurs: int = 20             # pixels in 33 ms
    clean: int = 300            # of a clear movement: so much the best shift stands out (SceneMotion.quality)
    briefly: int = 200          # ms: so long what was known before is trusted
    recent_for: int = 300       # ms: from then on the recent look, perhaps already of what covers it, does not count
    blind: int = 500            # ms: a picture darker or brighter
    black: int = 5              # than this on average shows nothing for so long
    white: int = 245
    half: int = 150             # so unlike may the side of a subject be that shows beside something, and that much less than 8/5 elsewhere
    standing: int = 60          # pixels a second: what moves no faster through the scene stands
    loose: int = 110            # so unlike may it look where it stands, and this much more like itself than all around
    beside: int = 40
    press_again: int = 1000     # ms: so long a bird that could not be seen at the press is looked for there again
    first_only: int = 3000      # ms: from then on only the look of the half-press counts

CAMERA_COLOUR = os.environ.get('COLOUR') != 'full'       # the simulator's reduced pictures as the camera has them; what that changes: ultratrack/docs/ultratrack.md

def as_camera(levels):
    """Reduced pictures as the camera has them: two pixels beside each other share their colour (4:2:2)."""
    out = {}
    for w, a in levels.items():
        out[w] = a = np.array(a, np.int16)
        a[:, ::2, 1:] = a[:, 1::2, 1:] = (a[:, ::2, 1:] + a[:, 1::2, 1:] + 1) >> 1
    return out

def simulated(levels):
    return as_camera(levels) if CAMERA_COLOUR else levels

SIDE = 107                      # 1:1: the firmware has the picture in columns 107 to 532 of 640 (0x1893670, 0x18a0058)

class Pyramid:
    """The camera's own reduced images: {width: h x w x 3 int16}, and
    which rows and columns hold the picture: `band` rows of 480 above and below it do not (3:2 and 1:1: 27, 16:9: 60, 4:3: 0),
    nor `side` of 640 columns left and right (1:1: SIDE)."""
    def __init__(s, image, band=chase.BAND, side=0):
        img = chase.to_ycc(image)
        s._set(simulated({w: chase.scale_image(img, w) for w in (320, 160, 80, 40)}), band, side)

    @classmethod
    def of(cls, levels, band=chase.BAND, side=0):
        s = cls.__new__(cls)
        s._set(levels, band, side)
        return s

    def _set(s, levels, band, side):
        s.band, s.side = band, side
        s.level = {w: a.astype(np.int16) for w, a in levels.items()}
        s.cols = {w: (l, w - l) for w in s.level for l in [2 * -(-side * w // 1280)]}         # even ones: two share their colour
        s.rows = {w: (-(-band * w // 640), (480 - band) * w // 640) for w in s.level}

def box_mean(a, r=2):
    """Mean of (2r+1)^2 pixels, edges repeated (two running sums)."""
    p = np.pad(a.astype(np.int32), r + 1, 'edge').cumsum(0).cumsum(1)
    n = 2 * r + 1
    return (p[n:-1, n:-1] - p[:-n - 1, n:-1] - p[n:-1, :-n - 1] + p[:-n - 1, :-n - 1]) // (n * n)

class SceneMotion:
    """Shift of the whole picture between two frames: truncated differences on detail images, so the parts that move
    otherwise count little. Full search at 40 wide, the best few refined at 80 and the best one at 160."""
    REACH = 23, 11              # at 40 wide: 368 x 176 pixels
    KEEP = 4
    EVIDENCE = 128              # of 256 a grey level
    BLOCK, DETAIL, PLACES = 8, 384, 6       # detail counts by blocks of 64 pixels: 1.5 levels on average, in six of them
    AROUND = 32, 24             # samples at 160 wide each way: the movement is measured around the subject
    BRIDGED = 3                 # frames in which the movement from an older one is tried
    FAR = 200 * SUB             # the older picture is replaced beyond this shift

    def __init__(s):
        s.last, s.ops, s.noise = None, 0, 1
        s.rich = False                          # there was detail all over the picture when its movement was last clear
        s.torn = False                          # so now it moved too far or was blurred too much
        s.before = None                         # the frame before the last one, if the movement to that was unclear; how far the content
        s.skipped = 0                           # has moved since as far as is known, and for how many frames it was tried; how many were unclear in a row
        s.places = s.PLACES
        s.key, s.kx, s.ky = None, 0, 0          # an older picture, and how far the content has moved since

    def detail(s, pyramid):
        out = {}
        for w in (40, 80, 160):
            a, b = pyramid.rows[w]
            l, r = pyramid.cols[w]
            y = pyramid.level[w][a:b, l:r, 0]
            out[w] = np.clip(y - box_mean(y), -127, 127).astype(np.int8)     # 8 bits: larger differences are cut off at 60 anyway
            s.ops += (cost.RUNNING + cost.BOX + 2) * y.size
        return out

    def cost(s, a, b, dx, dy, cap, stride=(1, 1)):
        """Mean truncated difference x 256 where both images overlap, b shifted by (dx, dy) against a."""
        h, w = a.shape
        u = a[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)][::stride[0], ::stride[1]]
        v = b[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)][::stride[0], ::stride[1]]
        s.ops += int((cost.PLAIN if stride[1] == 1 else cost.APART) * u.size) + cost.SHIFT
        return int(np.minimum(np.abs(u.astype(np.int16) - v), cap).sum(dtype=np.int64)) * 256 // max(u.size, 1)

    def relit(s, k):
        """The light has changed by so much (ONE) at once: what is kept of the last frame is brought to it."""
        lit = lambda a: np.clip(a.astype(np.int32) * k // ONE, -127, 127).astype(np.int8)
        turn = lambda d: {w: lit(a) for w, a in d.items()} if d else d
        s.last, s.before = turn(s.last), s.before and (turn(s.before[0]), *s.before[1:])
        s.key = lit(s.key) if s.key is not None else None

    def step(s, pyramid, at=None, bridge=False):
        """(dx, dy, sure): where the content went since the last frame. at: where in the last frame it is asked for, 1/16 pixel; the hand
        also rolls the camera, so it is not the same everywhere.
        bridge: if the last frame's movement was unclear, measure from the frame before it, or if that is unclear too, from the last one."""
        s.ops, now, s.top = 0, s.detail(pyramid), pyramid.rows[160][0]
        s.left = pyramid.cols[160][0]
        before, last, s.before, s.last = s.before if bridge else None, s.last, None, now
        if before:
            old, x, y, frames = before
            dx, dy, sure = s.between(old, now, at and (at[0] - x, at[1] - y))
            if sure:
                s.skipped, s.before = 0, None
                return dx - x, dy - y, True
        dx, dy, sure = s.between(last, now, at)
        if before:                              # what was not seen of the movement then is still missing: try again with the next one
            s.before = (old, x + dx * sure, y + dy * sure, frames + 1) if frames < s.BRIDGED else None
        return dx, dy, sure

    def between(s, last, now, at):
        s.torn = False
        if last is None:
            s.key, s.sparse = now[160], int(s.full(now[80], s.DETAIL * 4 // 5).sum()) < s.PLACES
            return 0, 0, True
        cap = {w: int(np.clip(3 * int(np.abs(last[w].astype(np.int16)).mean(dtype=np.float64) + 1), 6, 60)) for w in now}
        rx, ry = s.REACH
        a, b = last[40], now[40]
        c = np.array([[s.cost(a, b, x, y, cap[40], (2, 1)) for x in range(-rx, rx + 1)] for y in range(-ry, ry + 1)])
        typical = int(np.median(c))
        # a far shift is judged on a small overlap, where chance does better: it has to be clearly better
        c = c + typical * (np.abs(np.arange(-rx, rx + 1)) * 3 // 2 + np.abs(np.arange(-ry, ry + 1))[:, None] * 2) // 256
        best, left = [], c.copy()
        for _ in range(s.KEEP):
            j, i = np.unravel_index(left.argmin(), left.shape)
            best.append((i - rx, j - ry))
            left[max(0, j - 1):j + 2, max(0, i - 1):i + 2] = 1 << 30
        if (0, 0) not in best:
            best.append((0, 0))
        fine = {}
        for x, y in best:
            for v in range(2 * y - 1, 2 * y + 2):
                for u in range(2 * x - 1, 2 * x + 2):
                    if (u, v) not in fine:
                        fine[u, v] = s.cost(last[80], now[80], u, v, cap[80])
        x, y = min(fine, key=lambda k: (fine[k], abs(k[0]) + abs(k[1])))
        far = [v for k, v in fine.items() if max(abs(k[0] - x), abs(k[1] - y)) > 2]
        rival = min(far) if far else fine[x, y] * 2
        s.quality = 256 * min(rival, typical) // max(fine[x, y], 1)          # 256 = nothing stands out
        sure = s.quality > 256 * 1.12
        # Moving all detail out of the overlap also matches, and so do the grey steps of an empty sky. If the match gets
        # worse by less than half a grey level three samples beside it, only a clear and near one is believed
        beside = sum(s.cost(last[80], now[80], x + u, y + v, cap[80]) for u, v in ((3, 0), (-3, 0), (0, 3), (0, -3))) // 4
        if s.places and not s.enough(last[80], x, y) or beside - fine[x, y] < s.EVIDENCE and (not sure or max(abs(x), abs(y)) > 20):
            s.key, s.kx, s.ky = now[160], 0, 0
            s.torn = s.rich
            s.before = (last, 0, 0, 1) if s.skipped < 2 else None
            s.skipped += 1
            return 0, 0, False
        s.skipped = 0
        if sure:
            s.rich = int(s.full(now[80]).sum()) >= 3 * s.PLACES or s.rich and s.quality < 512       # less of it, but blurred: still a scene
        dx, dy, low, inside = s.fine(last[160], now[160], 2 * x, 2 * y, cap[160], at)
        s.noise = min(low // 256 + 1, 6)
        if not sure and s.rich:
            s.torn, s.before = True, (last, 0, 0, 1)
        # The same against an older picture, so that small errors do not add up from frame to frame
        kx, ky = s.kx + dx, s.ky + dy
        if sure and s.key is not None and abs(kx) < s.FAR and abs(ky) < s.FAR // 2:
            u, v, cost, inside = s.fine(s.key, now[160], (kx + 32) >> 6, (ky + 32) >> 6, cap[160], at and (at[0] - s.kx, at[1] - s.ky))
            if inside and 2 * cost <= 3 * low + 256 and max(abs(u - kx), abs(v - ky)) <= 6 * SUB:
                dx, dy = u - s.kx, v - s.ky
                s.kx, s.ky = u, v
                return int(dx), int(dy), sure
        s.key, s.kx, s.ky = now[160], 0, 0
        return int(dx), int(dy), sure

    def full(s, detail, least=DETAIL):
        """Which blocks have detail."""
        h, w = (v // s.BLOCK * s.BLOCK for v in detail.shape)
        d = np.abs(detail[:h, :w].astype(np.int16)).reshape(h // s.BLOCK, s.BLOCK, w // s.BLOCK, s.BLOCK).sum((1, 3), dtype=np.int32)
        s.ops += int(1.5 * h * w)
        return d * 256 >= least * s.BLOCK * s.BLOCK

    def enough(s, detail, x, y):
        """Is there detail in enough places, and does this shift keep a part of it in the picture? The grey steps of an empty sky and
        one bird do not tell how the camera moved, however well a shift fits them."""
        full = s.full(detail)
        h, w = (v * s.BLOCK for v in full.shape)
        j, i = np.nonzero(full)
        i, j = i * s.BLOCK + s.BLOCK // 2 + x, j * s.BLOCK + s.BLOCK // 2 + y
        stay = int(((0 <= i) & (i < w) & (0 <= j) & (j < h)).sum())
        return stay >= s.places and 5 * stay >= int(full.sum())

    def part(s, a, b, x, y, at):
        """The parts of a and b, 160 wide, around the place `at` of a, that show the same if the content moved by (x, y). None: too little there."""
        h, w = a.shape
        i, j = at[0] // (4 * SUB) - s.left, at[1] // (4 * SUB) - s.top
        out = []
        for k, d, n, r in ((i, x, w, s.AROUND[0]), (j, y, h, s.AROUND[1])):
            low, high = max(0, -d) + 2, n - max(0, d) - 2            # what is in both pictures, two samples beside it too
            if high - low < 2 * r:
                return None
            low = min(max(k - r, low), high - 2 * r)
            out.append((low, low + 2 * r))
        (l, q), (t, o) = out
        u = a[t:o, l:q]
        s.ops += int(cost.PLAIN * u.size)
        if 4 * int(np.abs(u.astype(np.int16)).sum()) * a.size < 3 * int(np.abs(a.astype(np.int16)).sum()) * u.size:
            return None
        return u, l, t

    def fine(s, a, b, x, y, cap, at=None, more=2):
        """(dx, dy in 1/16 pixel, cost, not at the edge) of the best shift within two pixels of (x, y) at 160 wide, around `at` up to three times that."""
        near = at and s.part(a, b, x, y, at)
        if near:
            m, l, t = near
            h, w = m.shape
            s.ops += int(25 * (cost.PLAIN * m.size + cost.SHIFT))
            c = np.array([[int(np.minimum(np.abs(m.astype(np.int16) - b[t + v:t + v + h, l + u:l + u + w]), cap).sum(dtype=np.int64)) * 256 // m.size
                           for u in range(x - 2, x + 3)] for v in range(y - 2, y + 3)])
        else:
            c = np.array([[s.cost(a, b, u, v, cap, (2, 2)) for u in range(x - 2, x + 3)] for v in range(y - 2, y + 3)])
        j, i = np.unravel_index(c.argmin(), c.shape)
        if near and more and not (0 < i < 4 and 0 < j < 4):         # rolled so far that it is another shift here
            return s.fine(a, b, int(x - 2 + i), int(y - 2 + j), cap, at, more - 1)
        return (SUB * 4 * (x - 2 + i) + 4 * vertex(c[j], i), SUB * 4 * (y - 2 + j) + 4 * vertex(c[:, i], j), int(c[j, i]),
                0 < i < 4 and 0 < j < 4)

def vertex(c, i):
    """Offset (1/16) of the minimum of three costs around i: two lines of equal slope, as fits absolute differences."""
    if not 0 < i < len(c) - 1:
        return 0
    l, m, r = int(c[i - 1]), int(c[i]), int(c[i + 1])
    d = max(l, r) - m
    return SUB * (l - r) // (2 * d) if d > 0 else 0

# --- the look of the subject -----------------------------------------------------------------------

INNER, OUTER, WIDE = (320, 12), (160, 20), (80, 9)  # (image width, samples): 24, 80 and 72 pixels of 640 wide
# the inner area votes in 3x3 patches, the outer in 5x5, 4x4 samples each. A patch may belong to the background: it then stayed with the scene
STAYED = 40                                     # cost of claiming that
PATCH = 4
AGAIN = 8                                       # frames in a row in which the size fits after a blur, until it is the subject again
INNER_WEIGHT = np.array([1, 2, 1, 2, 4, 2, 1, 2, 1], np.int32)
OUTER_WEIGHT = np.pad(np.array([[2, 2, 2], [2, 4, 2], [2, 2, 2]], np.int32), 1, constant_values=1).ravel()


def side(n, k, middle):
    """The patches of n x n on one side of the middle, which is in it or not: left, right, upper, lower."""
    at = np.arange(n * n) % n if k < 2 else np.arange(n * n) // n
    at = at if k % 2 else n - 1 - at
    return at >= n // 2 + (not middle)

INNER_ROWS = OUTER_WEIGHT * [k % 5 in (1, 2, 3) for k in range(25)], OUTER_WEIGHT * [k // 5 in (1, 2, 3) for k in range(25)]     # the strip is no longer than the subject
# what shows first of a subject that comes out from behind something, per side: a strip, then half of it
PARTS = [[(INNER_WEIGHT * side(3, k, False), INNER_ROWS[k < 2] * side(5, k, False)), (INNER_WEIGHT * side(3, k, True), OUTER_WEIGHT * side(5, k, True))]
         for k in range(4)]

def between(a):
    """Lowest and highest value that a sample can have when the picture moves by up to half a sample: halfway to each of its neighbours. Leaves and
    grass are as fine as the samples, so what a sample shows depends on where it lies."""
    m, near = a[1:-1, 1:-1], [a[:-2, 1:-1], a[2:, 1:-1], a[1:-1, :-2], a[1:-1, 2:]]
    return (m + np.minimum(m, np.min(near, 0))) // 2, (m + np.maximum(m, np.max(near, 0)) + 1) // 2

class Look:
    """Samples of the subject at three scales, and how much contrast each has."""
    GREY = np.array([0, 128, 128])
    clip = os.environ.get('LIGHT') != 'before'  # white stays white; LIGHT=before: the light as before ultratrack/docs/study/brightness.md, "UltraTrack", for comparisons

    def __init__(s, pyramid, x, y, light=ONE):
        s.at, s.wide, s.scale, s.light = {}, {}, {}, light
        for w, n in (INNER, OUTER, WIDE):
            wide = cut(pyramid.level[w], w, n + 2, x, y, pyramid.rows[w], pyramid.cols[w])
            a = wide[1:-1, 1:-1]
            s.at[w], s.wide[w] = a, wide        # one sample more on every side: for `between`
            y_ = a[..., 0].astype(np.int32)
            s.scale[w] = int(np.abs(y_ - int(y_.mean())).sum()) // y_.size, int(np.abs(a[::2, ::2, 1:].astype(np.int32) -
                              a[::2, ::2, 1:].astype(np.int32).sum((0, 1)) // (a[::2, ::2, 0].size)).sum()) // a[::2, ::2, 0].size

        s.x, s.y = x, y                         # carried along by the scene: where the background around it is now

    def lit(s, w, light, loose):
        """The samples at the brightness of the picture now, and between what they may lie: themselves, or if loose, what `between` says. Small
        changes of the light stay in: they are errors of the measurement as well."""
        a = np.stack([s.at[w], *(between(s.wide[w]) if loose else (s.at[w], s.at[w]))]).astype(np.int32)
        k = ONE * light // s.light
        a = a if abs(k - ONE) < ONE // 16 else (a - s.GREY) * k // ONE + s.GREY
        return np.clip(a, 0, 255) if s.clip else a

    def contrast(s, w, light):
        k = ONE * light // s.light
        return s.scale[w][0] if abs(k - ONE) < ONE // 16 else s.scale[w][0] * k // ONE

    def arrays(s):
        return list(s.at.values())

def brighter(a, b, dx, dy):
    """How much brighter b is than a, in ONE, counted only where both show the same: rows x columns 40 wide, content moved by (dx, dy)
    1/16 pixel from a to b (as `rows` in ultratrack/sim/exposure_match.py: after a swing the rest shows other things)."""
    x, y = (dx + 8 * SUB) // (16 * SUB), (dy + 8 * SUB) // (16 * SUB)
    h, w = a.shape
    u = a[max(0, -y):h - max(0, y), max(0, -x):w - max(0, x)]
    v = b[max(0, y):h - max(0, -y), max(0, x):w - max(0, -x)]
    if min(u.shape) < 4:
        return ONE
    u = max(int(u.sum(dtype=np.int64)), 1)
    return min(max((int(v.sum(dtype=np.int64)) * ONE + u // 2) // u, ONE // 16), 16 * ONE)

def usual(a, b, dx, dy, middle, until=ONE):
    """How much brighter b is than a, in ONE, as `brighter`, but that of the middle sample: the largest that more than half of them reach. What
    came into the picture, or went by a little beside the movement as measured, says nothing then. And only samples about as bright as `middle`, the subject:
    a camera makes dark things brighter by more than bright ones, and white ones not at all, so with other samples the way up and the way down differ, and
    the light doesn't come back to where it was (ultratrack/docs/study/brightness.md). until: the same
    for the picture before b. None if both show too little of the same."""
    x, y = (dx + 8 * SUB) // (16 * SUB), (dy + 8 * SUB) // (16 * SUB)
    h, w = a.shape
    if min(h - abs(y), w - abs(x)) < 4:
        return None
    u = a[max(0, -y):h - max(0, y), max(0, -x):w - max(0, x)].astype(np.int32)
    v = b[max(0, y):h - max(0, -y), max(0, x):w - max(0, -x)].astype(np.int32)
    ok = (u >= 8) & (v >= 8) & (u < 240) & (v < 240)
    like = ok & (u + v >= middle) & (u + v <= 3 * middle)
    take = like if like.sum() >= 32 else ok
    if take.sum() < 32:
        return None
    u, v = u[take], v[take]
    k = min(max(int(np.sort(v * ONE // u)[(len(u) - 1) // 2]), ONE // 16), 16 * ONE - 1)
    n = int((np.abs(v * ONE - u * k) * 8 <= u * k + 8 * ONE).sum())                    # within an eighth and a level
    if (3 * n < 2 * len(u)) if 4 * abs(k - until) > until and 4 * abs(k - ONE) > ONE else (3 * n < len(u)):       # it is not the same that they show: something is in front of it, or the movement was too fast or is not known.
        return None
    return k

def corner(w, n, x, y):
    """Top left sample of an n x n area centred on (x, y)."""
    q = SUB * 640 // w
    return (x - n * q // 2 + q // 2) // q, (y - n * q // 2 + q // 2) // q

def cut(img, w, n, x, y, rows, cols):
    i, j = corner(w, n, x, y)
    return img[np.clip(np.arange(j, j + n), rows[0], rows[1] - 1)][:, np.clip(np.arange(i, i + n), cols[0], cols[1] - 1)]

def nearest(a, b):
    """a / b to the nearest, the same for both signs."""
    n = (2 * abs(int(a)) + b) // (2 * b)
    return n if a >= 0 else -n

class Tracker:
    def __init__(s, start, tuning=None, band=chase.BAND, side=0):
        s.t, s.band, s.side = tuning or Tuning(), band, side
        s.px, s.py = (int(round(v * SUB)) for v in start)
        s.vx = s.vy = 0                         # the subject's own movement, 1/16 pixel per frame
        s.time = s.dt = s.last = None
        s.light = ONE                           # of the picture, since the half-press
        s.owed = ONE                            # small changes of it that do not count yet
        s.ux = s.uy = 0                         # its movement in the picture
        s.agreed, s.steady, s.still, s.ghost = 0, (0, 0), 0, None    # its movement through the scene over the last frames; how long a spot has not shown it;
                                                # and where it is by now if that spot was none
        s.trial = None                          # where a spot was found that has to show that it moves like the subject
        s.course, s.walked = (0, 0), 0          # its own movement in 1024 ms, the mean over its last frames, and over how many
        s.ahead = None                          # where it is if it has gone on like that since it was last seen well
        s.part, s.whole = False, 0              # only a side of it was seen in the last frame; when it was last seen whole
        s.adrift = False                        # the scene lost its way since the subject was last seen: it can be anywhere
        s.known = 0                             # frames in a row that it was seen as a spot and the scene's shift was known
        s.scene, s.origin, s.first, s.recent = SceneMotion(), None, None, None
        s.state, s.unseen, s.seen_at = LOCKED, 0, 0
        s.pressed = None                        # the time of the first frame
        s.tried = 0                             # when a spot was last tried for plain surroundings
        s.gone = 0                              # frames in which something had left the box's place
        s.sure_at = s.own = 0                   # when it was last seen without the scene's help, and its own speed then
        s.turned = -1000                        # when the picture last moved fast enough to be blurred
        s.renewed = 0                           # when the recent look was taken
        s.changed = s.kept_for = s.slow = 0

    def count(s, what, instructions):
        what = {INNER: 'inner', OUTER: 'outer', WIDE: 'wide'}.get(what, what)
        s.spent[what] = s.spent.get(what, 0) + instructions

    # costs -------------------------------------------------------------------------------------------
    def surface(s, look, scale, x, y, rx, ry, loose=False):
        """Difference of `look` from every place within (rx, ry) samples of (x, y), per patch, 256 = like chance.
        A brightness change of the whole area by up to 16 levels (inner: 8) is free. Returns costs[ny, nx, patches], left, top; outside: 512.
        loose: what lies between neighbouring samples of the look is no difference (`between`)."""
        w, n = scale
        img, (tmpl, low, high) = s.pyramid.level[w], look.lit(w, s.light, loose)
        a, b = s.pyramid.rows[w]
        l, r = s.pyramid.cols[w]
        i0, j0 = corner(w, n, x, y)
        i, j = np.arange(i0 - rx, i0 + rx + 1), np.arange(j0 - ry, j0 + ry + 1)
        ii = np.clip(np.arange(i[0], i[-1] + n), l, r - 1); jj = np.clip(np.arange(j[0], j[-1] + n), a, b - 1)
        win = np.lib.stride_tricks.sliding_window_view(img[jj][:, ii].astype(np.int32), (n, n), (0, 1))     # ny nx c n n
        d = win[:, :, 0] - tmpl[..., 0]
        most = 8 if scale is INNER else 16
        off = np.clip(d.sum((2, 3)) // (n * n), -most, most)[..., None, None]
        if loose:
            s.count(scale, 14 * 3 * n * n)
        contrast = look.contrast(w, s.light)
        cap = min(max(3 * contrast, 24), 90)
        # as far as it lies outside of what the look can show there: two saturated subtractions, as many as the absolute difference takes
        y = win[:, :, 0] - off
        e = np.minimum(np.maximum(np.maximum(y - high[..., 0], low[..., 0] - y), 0), cap)
        v, lo, hi = win[:, :, 1:, ::2, ::2], low[::2, ::2, 1:].transpose(2, 0, 1), high[::2, ::2, 1:].transpose(2, 0, 1)
        g = np.minimum(np.maximum(np.maximum(v - hi, lo - v), 0), 40).sum(2)
        s.count(scale, cost.surface(len(i) * len(j), n, 1 if scale is WIDE else (n // PATCH) ** 2))
        if scale is not WIDE:
            k, m = n // PATCH, PATCH
            e = e.reshape(*e.shape[:2], k, m, k, m).sum((3, 5)).reshape(*e.shape[:2], -1) * 256 // (m * m)
            g = g.reshape(*g.shape[:2], k, m // 2, k, m // 2).sum((3, 5)).reshape(*g.shape[:2], -1) * 256 // (m * m // 4)
        else:
            e, g = e.sum((2, 3))[..., None] * 256 // (n * n), g.sum((2, 3))[..., None] * 256 // (n * n // 4)
        floor = 256 * s.scene.noise
        c = (np.maximum(e - floor, 0) + np.maximum(g - floor, 0)) // (contrast + 3 + s.scene.noise)
        cx, cy = i + n // 2, j + n // 2
        out = (cx < l) | (cx >= r)
        c[:, out] = 512
        c[(cy < a) | (cy >= b)] = 512
        return np.minimum(c, 512), int(i[0]), int(j[0])

    def stayed(s, look, loose=False):
        """Cost of the patches of `look` where the scene carried them, inner and outer. Once per frame and look."""
        if (id(look), loose) not in s.kept:
            s.kept[id(look), loose] = tuple(s.surface(look, scale, look.x, look.y, 0, 0, loose)[0][0, 0] + STAYED for scale in (INNER, OUTER))
        return s.kept[id(look), loose]

    def joint(s, look, x, y, reach, loose=False):
        """Inner and outer area together on the 320 wide grid within `reach` samples (even) of (x, y). Each patch counts
        as moved with the subject or as left behind, whichever fits better; the middle one always is the subject, and has to
        fit by itself: the others may all be sky, which fits anywhere."""
        inner, i0, j0 = s.surface(look, INNER, x, y, reach, reach, loose)
        r = reach // 2 + 1
        outer, i1, j1 = s.surface(look, OUTER, x, y, r, r, loose)
        for costs, left in zip((inner, outer), s.stayed(look, loose)):
            for k in range(costs.shape[2]):
                if k != costs.shape[2] // 2:
                    np.minimum(costs[..., k], left[k], out=costs[..., k])
        mid_in, mid_out = inner[..., 4], outer[..., 12]
        inner = (inner * INNER_WEIGHT).sum(2) // 16
        outer = (outer * OUTER_WEIGHT).sum(2) // int(OUTER_WEIGHT.sum())
        # centre of an inner cell in outer cells: ((i + 6) / 2 - 10)
        n = 2 * reach + 1
        s.count('join', n * n * (9 * cost.JOIN + cost.PLACE) + (2 * r + 1) ** 2 * 25 * cost.JOIN)
        oi = np.clip((np.arange(i0, i0 + n) + 6) // 2 - 10 - i1, 0, 2 * r)
        oj = np.clip((np.arange(j0, j0 + n) + 6) // 2 - 10 - j1, 0, 2 * r)
        return np.maximum((inner + outer[oj][:, oi]) // 2, (mid_in + mid_out[oj][:, oi]) // 4), i0, j0

    def unlike_first(s, x, y):
        """How unlike the half-press it looks around (x, y), by the inner area alone."""
        return int((s.surface(s.first, INNER, x, y, 1, 1)[0] * INNER_WEIGHT).sum(2).min()) // 16

    def partly(s, look, x, y, reach, strips=True):
        """Best place near (x, y) if of the subject, which goes its way behind something, only one side shows: the one that comes
        out first, or shortly after it was seen whole, the one that goes in last. strips: also if less than half of it does. (Cost of that part, the least cost elsewhere, x, y)."""
        inner, i0, j0 = s.surface(look, INNER, x, y, reach, reach)
        r, n = reach // 2 + 1, 2 * reach + 1
        outer, i1, j1 = s.surface(look, OUTER, x, y, r, r)
        oi = np.clip((np.arange(i0, i0 + n) + 6) // 2 - 10 - i1, 0, 2 * r)
        oj = np.clip((np.arange(j0, j0 + n) + 6) // 2 - 10 - j1, 0, 2 * r)
        (u, v), best = s.course, None
        front = int(u > 0) if abs(u) >= abs(v) else 2 + (v > 0)
        for a, b in PARTS[front][not strips:] + (PARTS[front ^ 1][not strips:] if s.time - s.whole <= s.t.briefly else []):
            c = ((inner * a).sum(2) // int(a.sum()) + ((outer * b).sum(2) // int(b.sum()))[oj][:, oi]) // 2
            s.count('join', n * n * (6 * 2 + cost.PLACE) + (2 * r + 1) ** 2 * 15 * 2)
            j, i = (int(v) for v in np.unravel_index(c.argmin(), c.shape))
            rest = c.copy()
            rest[max(j - 4, 0):j + 5, max(i - 4, 0):i + 5] = 512
            got = int(c[j, i]), int(rest.min()), (i0 + i + 6) * 2 * SUB, (j0 + j + 6) * 2 * SUB
            if best is None or got[0] * best[1] < best[0] * got[1]:             # which stands out more
                best = got
        return best

    def left(s):
        """Something small in the middle of the first look has moved away from where the scene carried it, and the box did not go with it: the
        middle differs, all around it is the same but for the noise. (In real pictures the middle of something small differs in every frame,
        but what is around it then does too.)"""
        o = s.origin
        if max(abs(s.px - o.x), abs(s.py - o.y)) > 12 * SUB or o.scale[INNER[0]][0] < 7:        # less is noise
            return False
        inner = s.surface(o, INNER, o.x, o.y, 1, 1)[0].reshape(9, -1)
        inner = inner[inner.sum(1).argmin()]
        around = (int(inner.sum()) - int(inner[4])) // 8
        return around <= s.t.same_around and inner[4] >= max(s.t.left, 3 * around)

    def both(s, x, y, reach):
        a, i0, j0 = s.joint(s.first, x, y, reach)
        if s.recent is s.first:
            return a, a, i0, j0
        return a, s.joint(s.recent, x, y, reach)[0], i0, j0

    def far_cost(s, x, y):
        """Cost of being away from the expected place(s), for arrays of positions."""
        d = np.minimum(np.maximum(np.abs(x - s.ex), np.abs(y - s.ey)),
                       np.maximum(np.abs(x - s.ex - s.vx), np.abs(y - s.ey - s.vy)))
        slope = np.minimum(d, 8 * SUB) * 4 // SUB
        d = d // (8 * SUB)
        bits = np.zeros_like(d)
        for k in range(6):
            bits += (d >> k) > 0
        # what runs off while it is blurred is far away by the time it can be seen again
        return slope + bits * (s.t.prior if s.gap < 80 or s.tones.r else s.t.prior // 2)

    def look_around(s, x, y, reach):
        """Best place near (x, y): (total, first, recent, x, y)."""
        a, b, i0, j0 = s.both(x, y, reach)
        q = 2 * SUB
        xs, ys = np.meshgrid((np.arange(i0, i0 + a.shape[1]) + 6) * q, (np.arange(j0, j0 + a.shape[0]) + 6) * q)
        looks = (a + b) // 2
        total = looks + s.far_cost(xs, ys)
        j, i = np.unravel_index(total.argmin(), total.shape)
        # where the scene puts it, if nothing says otherwise: on a plain subject every place fits, and noise would decide
        cj, ci = (int(np.abs(v - e).argmin()) for v, e in ((ys[:, 0], s.ey), (xs[0], s.ex)))
        gain = int(looks[cj, ci] - looks[j, i])
        if max(abs(int(xs[0, ci]) - s.ex), abs(int(ys[cj, 0]) - s.ey)) <= SUB and gain <= s.t.same:
            # a slow movement of its own shows up only against a look some frames old, so the recent one is kept then
            s.doubt = max(abs(int(xs[0, i]) - s.ex), abs(int(ys[j, 0]) - s.ey)) > 2 * SUB
            return int(total[cj, ci]), int(a[cj, ci]), int(b[cj, ci]), int(s.ex), int(s.ey)
        px = int(xs[j, i]) + 2 * vertex(looks[j], i)
        py = int(ys[j, i]) + 2 * vertex(looks[:, i], j)
        return int(total[j, i]), int(a[j, i]), int(b[j, i]), px, py

    def look_there(s, x, y, reach):
        """The same if something else than the scene says that it is there."""
        held, s.ex, s.ey = (s.ex, s.ey), x, y
        out = s.look_around(x, y, reach)
        s.ex, s.ey = held
        return out

    def slipped(s, near, seen):
        """A plain subject that walks can get away from the box little by little, and the recent look goes along with the box. Then the
        first one fits much better somewhere beside it. seen: near is no cover before the subject, so less will do."""
        a, i0, j0 = s.joint(s.first, near[3], near[4], 16)
        j, i = np.unravel_index(a.argmin(), a.shape)
        if a[j, i] + (max(s.t.gain, a[j, i] // 3) if seen and a[j, i] <= s.t.away else a[j, i] + 10) > near[1]:
            return None
        x, y = (i0 + int(i) + 6) * 2 * SUB, (j0 + int(j) + 6) * 2 * SUB
        return int(a[j, i]), int(a[j, i]), int(a[j, i]), x, y

    def far_places(s, wide):
        """Candidates from the 80 wide image, best first."""
        rx, ry = wide if not s.adrift else (32, 20)
        # not seen for a while: also the places too far away, the left and the right half of the picture in turn
        side = s.unseen % 3 if s.gap >= s.t.search_after or s.adrift else 0
        at = (s.ex, s.ey) if not side else (((160 if side == 1 else 480) if not s.side else (240 if side == 1 else 400)) * SUB, 240 * SUB)
        rx = rx if not side else 20
        c = 0
        for look in {id(l): l for l in (s.first, s.recent)}.values():
            m, i0, j0 = s.surface(look, WIDE, *at, rx, ry)
            c = c + m[..., 0]
        q, out = 8 * SUB, []
        xs = (np.arange(i0, i0 + c.shape[1]) * 2 + 9) * q // 2
        ys = (np.arange(j0, j0 + c.shape[0]) * 2 + 9) * q // 2
        if not s.adrift:
            c = c + s.far_cost(*np.meshgrid(xs, ys))
        for _ in range(3):
            j, i = np.unravel_index(c.argmin(), c.shape)
            if c[j, i] >= 1 << 20:
                break
            out.append((int(xs[i]), int(ys[j])))
            c[max(0, j - 2):j + 3, max(0, i - 2):i + 3] = 1 << 20
        return out

    def blind(s, time):
        """Is the picture black or white at once? Not for longer than half a second: then that is the light there is."""
        if s.last is None or time - s.time > s.t.blind:
            return False
        a, b = s.pyramid.rows[40]
        l, r = s.pyramid.cols[40]
        now, was = (int(v.sum(dtype=np.int64)) // v.size for v in (s.pyramid.level[40][a:b, l:r, 0], s.last))
        s.count('light', cost.PLAIN * s.last.size)
        return now < s.t.black and was >= 3 * s.t.black or now > s.t.white and was < s.t.white - 25

    # one frame ---------------------------------------------------------------------------------------
    def step(s, image, time):
        s.gap = time - s.seen_at                # ms since it was seen
        s.pyramid, s.spent, s.kept = image if isinstance(image, Pyramid) else Pyramid(image, s.band, s.side), {}, {}
        if s.first is None:                     # a press on a black or white picture waits for one that shows something
            (a, b), (l, r) = s.pyramid.rows[40], s.pyramid.cols[40]
            now = s.pyramid.level[40][a:b, l:r, 0]
            mean = int(now.sum(dtype=np.int64)) // now.size
            s.pressed = time if s.pressed is None else s.pressed
            if not s.t.black <= mean <= s.t.white and time - s.pressed <= s.t.blind:
                x, y = s.px / SUB, s.py / SUB
                return Result(x, y, ANCHORED, shown.Shown(x, y, shown.USUAL, False, x, y), 512, 512, cost.FRAME)
            s.whole = s.tried = time
            s.turned = time - 1000
        if s.blind(time):                       # nothing is touched, so the next picture is compared with the last one that showed something
            s.state, s.shift = SEARCHING if s.gap >= s.t.search_after else ANCHORED, (0, 0)
            return s.result(512, 512, False)
        if s.time is not None and time > s.time:            # movements are per frame: after a longer one they are larger
            dt = time - s.time
            if s.dt and dt != s.dt:
                scaled = lambda v: nearest(int(v) * min(dt, 4 * s.dt), s.dt)
                s.vx, s.vy, s.ux, s.uy = map(scaled, (s.vx, s.vy, s.ux, s.uy))
                s.steady = tuple(map(scaled, s.steady))
            s.dt = dt
        s.time = time
        a, b = s.pyramid.rows[40]
        l, r = s.pyramid.cols[40]
        if s.last is not None:
            now, was = (int(v.sum(dtype=np.int64)) // v.size for v in (s.pyramid.level[40][a:b, l:r, 0], s.last))
            k = now * ONE // max(was, 1) if s.steady_light else brighter(s.last, s.pyramid.level[40][a:b, l:r, 0], 0, 0)
            if not ONE // 2 <= k <= 2 * ONE:
                s.scene.relit(k)
        dx, dy, sure = s.scene.step(s.pyramid, (s.px, s.py), s.unseen > 0)
        if not sure:
            dx = dy = 0                         # perhaps only the subject has detail
        s.adrift = s.scene.torn or s.adrift and s.unseen > 0
        s.shift = dx, dy
        if s.dt and max(abs(dx), abs(dy)) * 33 >= s.t.blurs * SUB * s.dt:
            s.turned = time
        last, s.last = s.last, s.pyramid.level[40][a:b, l:r, 0]
        if s.steady_light:
            s.measure(last is None, dx, dy)
        elif last is not None:
            k = brighter(last, s.last, dx, dy)
            s.owed = (s.owed * k + ONE // 2) // ONE       # small changes are added up until they count
            if abs(s.owed - ONE) > ONE // 100:
                s.light, s.owed = min(max((s.light * s.owed + ONE // 2) // ONE, ONE // 16), 16 * ONE), ONE
        if s.first is None:
            return s.begin(time, press.spot(s.pyramid, s.px, s.py))
        s.ex, s.ey = s.px + dx, s.py + dy                   # where the scene puts it
        was, scene = (s.px, s.py), (s.ex, s.ey)
        if blob.FLOCK and s.unseen % 3 == 2 and time - s.pressed <= s.t.press_again and s.plain and s.scene.sparse and not s.blob.r and not s.tones.r:
            found = press.spot(s.pyramid, s.ex, s.ey)   # nothing at the press and nothing around it: perhaps a bird that showed its wings from the edge just then
            if found[0].r:
                return s.begin(time, found)
            s.count('blob', found[0].ops)
            return s.wait(512, 512)
        for look in {id(l): l for l in (s.origin, s.first, s.recent)}.values():
            look.x, look.y = look.x + dx, look.y + dy
        s.doubt = False
        s.blob.ops = s.tones.ops = 0
        s.known = (min(s.known + 1, 8) if not s.unseen else s.known) if sure else 0
        s.blob.time, s.blob.rich = time, s.scene.rich
        if s.steady_light:
            s.tones.lit = max(ONE * s.light // s.tones_light, 1)
        # not seen for a while, both are looked for all over the picture, and the looks far away: too much for one frame, so they take turns
        turns = s.gap > s.t.briefly and s.blob.r and s.tones.r
        crowd = s.blob.r and s.gap <= 400 and s.blob.flock()     # then its tones and its look say nothing: the others have the same
        for cue in (s.blob, s.tones):
            if cue is s.tones and (turns and s.unseen % 2 or crowd):
                continue
            spot = cue.find(s.pyramid, was[0] + s.ux, was[1] + s.uy, min(24 + max(s.gap - 20, 0) * 3 // 8, 320), s.ex + s.vx, s.ey + s.vy)
            if spot and s.stood_still(sure) and s.gap <= s.t.briefly:
                x, y = cue.place(spot)              # what stood in the scene until now has not jumped: that is another thing of its tone
                spot = spot if max(abs(x - scene[0]), abs(y - scene[1])) <= max(16 * SUB, cue.r * blob.CELL) else None
            if spot:
                x, y = cue.place(spot)
                if cue is s.tones and not s.believed(x, y, dx, dy):
                    break
                cue.took(spot)
                if cue is s.blob:
                    s.trial, s.still = None, 0
                if not cue.even:                            # it has a pattern of its own: that says more exactly where it is
                    fine = s.look_there(x, y, 6)
                    if fine[1] <= s.t.change:
                        x, y = fine[3:]
                s.tones.learn(s.pyramid, x, y, cue is s.blob)
                if s.still and s.ghost:
                    s.ghost = s.ghost[0] + dx + s.steady[0], s.ghost[1] + dy + s.steady[1]
                else:
                    s.ghost = x, y
                toned, r = cue is s.tones, s.accept(x, y, time)             # which may take both anew
                if toned and not s.blob.r and time - s.tried >= 100:       # pressed before leaves, perhaps in the open by now
                    s.tried, new = time, blob.Blob(s.pyramid, s.px, s.py)
                    s.count('blob', new.ops)
                    if new.r and s.tones.r // 2 <= new.r <= 3 * s.tones.r:
                        s.blob, s.scene.places = new, s.scene.PLACES
                if s.known < 4:
                    s.steady = 0, 0
                elif not s.still:
                    s.steady = tuple(w + nearest(v - w, 6) for w, v in zip(s.steady, (s.vx, s.vy))) if any(s.steady) else (s.vx, s.vy)
                return r
        else:
            if not turns or not s.unseen % 2:
                s.trial, s.still = None, 0
        if s.tones.r:                                       # where a bird goes on to; the scene says it only after a few frames
            if s.known >= 4:
                if not s.unseen and max(map(abs, s.steady)) >= 2 * SUB:
                    s.vx, s.vy = s.steady                   # without the last wing beat
                s.ex, s.ey = s.ex + s.vx, s.ey + s.vy
            else:                                           # it flew, or it stands in the scene
                x, y = was[0] + s.ux, was[1] + s.uy
                if not (sure and s.scene.rich and s.unlike_first(s.ex, s.ey) <= s.unlike_first(x, y)):
                    s.ex, s.ey = x, y
            s.ex, s.ey = s.inside(s.ex, s.ey, 0)            # the photographer turns after it
            s.tones.learn(s.pyramid, s.ex, s.ey, False)
        if crowd:
            return s.wait(512, 512)
        near = s.look_around(s.ex, s.ey, 8 if s.gap < 100 else 12)
        if max(abs(s.vx), abs(s.vy)) > 6 * SUB:             # and where it runs to
            near = min(near, s.look_around(s.ex + s.vx, s.ey + s.vy, 4))
        t, seen = s.t, None
        far = [s.look_around(x, y, 4) for x, y in s.far_places((16, 13) if s.gap < 80 else (32, 20))] if not turns or s.unseen % 2 else []
        close = lambda o: max(abs(o[3] - near[3]), abs(o[4] - near[4])) <= 16 * SUB
        near = min([near] + [o for o in far if close(o)])           # just outside the window around the expected place
        far = [o for o in far if max(abs(o[3] - near[3]), abs(o[4] - near[4])) > 16 * SUB]
        looks = lambda o: (o[1] + o[2]) // 2
        away = s.gap > 120                          # what covers it may look a little like it
        def fits(o, first, recent, margin):
            rival = min([looks(p) for p in [near] + far if max(abs(p[3] - o[3]), abs(p[4] - o[4])) > 16 * SUB] + [512 if o is near and not away else t.nothing])
            if looks(o) + margin >= rival + (512 - t.nothing) * (margin < 0):
                return False
            # The recent look may have been taken in a blur. What is as good as the first look, and nothing else half as much, is the subject
            if o[1] <= t.sure_first and 5 * o[1] <= 2 * min([p[1] for p in [near] + far if max(abs(p[3] - o[3]), abs(p[4] - o[4])) > 16 * SUB] + [t.nothing]):
                return True
            return (o[1] <= first and o[2] <= recent or o[1] <= t.sure_first and o[2] <= t.clear or
                    looks(o) <= t.clear and 2 * looks(o) <= rival)
        # the recent look may have been taken in the blur of a turn; then the first one decides, and it is renewed below
        sharp = near[1] <= t.change
        if sharp or fits(near, t.far_first if away else t.lock_first, t.lock_recent, -512):
            seen = near
        elif s.changed and s.gap < 100 and near[2] <= t.renew // 2:       # it has been turning round for some frames, and is about to get a second look
            seen = near
        if far:
            f = min(far, key=looks)                 # a runner is far off within a frame: only how alike it is counts
            if fits(f, t.far_first, t.far_recent, t.margin):
                seen = f
        if seen and s.tones.r and not s.tones.there(s.pyramid, seen[3], seen[4]):
            seen = None
        if seen and s.plain and (not sure or s.inside(s.ex, s.ey, 0) != (s.ex, s.ey)):    # any place looks like nothing, and only the scene could say which it is
            seen = None
        if s.grain:           # small and detailed: only a place with that much detail can be the subject
            place = s.grain.find(s.pyramid, s.ex + s.vx, s.ey + s.vy, min(12 + max(s.gap - 40, 0) // 8, 40))
            kept, seen = seen, None
            if place:
                place = s.look_there(*place, 2)
                if place[1] <= t.far_first or place[2] <= t.lock_recent and not away:
                    seen = place
                if kept and kept[1] + t.margin // 2 < place[1] and s.grain.find(s.pyramid, *kept[3:], 2, 4):
                    seen = kept
            s.count('grain', s.grain.ops)
            s.grain.ops = 0
        s.follow_on(dx, dy)
        if seen is None and s.ahead and s.walked >= 4 and not s.plain and not s.tones.r and not s.grain:
            low, rest, x, y = s.partly(s.first, *s.ahead, 12)
            s.part = low <= t.half and 8 * low <= 5 * rest and (time - s.whole > t.briefly or max(abs(x - s.ahead[0]), abs(y - s.ahead[1])) <= 6 * SUB)
            if s.part:
                seen = low, low, low, x, y
        else:
            s.part = False
        s.slow = s.slow + 1 if near[1] > t.slipped else 0
        if s.slow and s.slow % 4 == 0:
            place = s.slipped(near, seen is near)
            if place:
                seen = place
        blurred = seen is None and s.in_the_blur(sure, time)
        if blurred:
            s.ex, s.ey = scene
        if seen is None and (blurred or s.stands(sure)):
            s.px, s.py, s.unseen, s.seen_at, s.state = int(s.ex), int(s.ey), 0, time, LOCKED
            return s.result(near[1], near[2])
        if seen is None:
            return s.wait(near[1], near[2])
        _, a, b, x, y = seen
        mx, my = x - scene[0], y - scene[1]
        if a <= t.change and not s.part:        # else something begins to cover it, and the place is wrong
            if not s.unseen:
                s.walked = min(s.walked + 1, 8)
                s.course = tuple(c + int((min(max(int(m), -40 * SUB), 40 * SUB) * 1024 // s.dt - c) / s.walked) for c, m in zip(s.course, (mx, my)))
            s.ahead = int(x), int(y)
        s.vx, s.vy = (int(s.vx + mx) // 2, int(s.vy + my) // 2) if max(abs(mx), abs(my)) < 12 * SUB else (int(mx) // (s.unseen + 1), int(my) // (s.unseen + 1))
        s.ux, s.uy = int(s.ux + x - s.px) // 2, int(s.uy + y - s.py) // 2
        s.whole = s.whole if s.part else time
        s.px, s.py, s.unseen, s.seen_at = int(x), int(y), 0, time
        s.state, s.sure_at, s.own = LOCKED, time, max(abs(s.vx), abs(s.vy))
        blurred = time - s.turned <= t.briefly // 2         # such a look is not what it looks like
        if not blurred:
            s.changed = s.changed + s.dt if a > t.change and b <= t.renew else 0
        if s.changed >= 130:                      # it looks different by now, gradually: compare with this look from here on
            s.changed = 0
            # but if a half of it looks as before, it only goes behind something
            if s.plain or max(map(abs, s.course)) <= s.t.standing * SUB or 5 * s.partly(s.first, s.px, s.py, 4, False)[0] > 4 * a:
                s.first = Look(s.pyramid, s.px, s.py, s.light)
        s.kept_for = s.kept_for + s.dt if s.doubt and s.kept_for < 200 else 0
        old = time - s.renewed >= t.hold or max(abs(dx), abs(dy)) > t.calm * SUB or b > t.hurry
        if b <= t.renew and a <= t.lock_first and old and not s.kept_for:
            s.recent = Look(s.pyramid, s.px, s.py, s.light)
            s.count('look', 10_000)
            s.renewed = time
        return s.result(a, b)

    steady_light = Look.clip                    # for tests: False as before
    LIT = 64 * SUB                              # the light is measured against a picture until the content has moved so far: errors add up only then
    def measure(s, begins, dx, dy):
        """The light of this frame. The content has moved by (dx, dy) since the last one."""
        if begins:
            a, b = s.pyramid.rows[40]
            s.middle = int(s.last[min(max(s.py >> 8, a), b - 1) - a, min(max((s.px >> 8) - s.pyramid.cols[40][0], 0), s.last.shape[1] - 1)])
            s.lit, s.lit_at, s.lit_x, s.lit_y, s.lit_seen = s.last, s.light, 0, 0, s.time
            return
        s.lit_x, s.lit_y = s.lit_x + dx, s.lit_y + dy
        until = s.light * ONE // s.lit_at
        for _ in range(2):                      # the second time by how bright the subject is between the two: then there and back are the same
            k = usual(s.lit, s.last, s.lit_x, s.lit_y, s.middle * ((s.lit_at + s.light) // 2) // ONE, until)
            if k:
                s.light = min(max(s.lit_at * k // ONE, ONE // 16), 16 * ONE)
        if k:
            s.lit_seen = s.time
        if k and max(abs(s.lit_x), abs(s.lit_y)) >= s.LIT or s.time - s.lit_seen >= 1000:     # not at once: what covers the view goes away again, and looks like a movement
            s.lit, s.lit_at, s.lit_x, s.lit_y, s.lit_seen = s.last, s.light, 0, 0, s.time

    def begin(s, time, found):
        """The press, or once more if nothing was there."""
        s.blob, s.px, s.py, s.grain = found
        s.state, s.unseen = LOCKED, 0
        s.origin = s.first = s.recent = Look(s.pyramid, s.px, s.py)
        s.plain = max(s.first.scale[w][0] for w in (INNER[0], OUTER[0])) <= 2 and not s.first.scale[INNER[0]][1] > 6
        # A subject that is no bird: what little detail there is, is the scene's. But if there is nothing at the press and next to nothing
        # in the picture, that is perhaps a bird, and does not say how the camera moves
        if s.blob.r or s.plain and s.scene.sparse:
            s.state = LOCKED if s.blob.r else ANCHORED
        else:
            s.scene.places = 0
        s.tones = blob.Tones(s.pyramid, s.px, s.py, s.blob)
        s.tones_light = s.light
        if s.grain:                         # that says more than its tones, of which there are some all around
            s.tones.r = 0
        s.seen_at = s.renewed = s.sure_at = time
        s.square = shown.Square(shown.size(s.blob.r or s.tones.r, s.grain.r if s.grain else 0))
        s.size, s.learned, s.known_at = grown.Size(), grown.ONE, grown.ONE
        return s.result(0, 0)

    def wait(s, first, recent):
        """It isn't seen: it is carried by the scene, or by its own flight."""
        t = s.t
        s.px, s.py = int(s.ex), int(s.ey)
        s.vx, s.vy = (nearest(s.vx * 7, 8), nearest(s.vy * 7, 8)) if not s.tones.r else (nearest(s.vx * 127, 128), nearest(s.vy * 127, 128))
        s.ux, s.uy = nearest(s.ux * 7, 8), nearest(s.uy * 7, 8)
        s.unseen += 1
        s.state = SEARCHING if s.gap >= t.search_after else ANCHORED
        if s.gap > t.recent_for:
            s.recent = s.first
        if s.gap > t.first_only:                # it can be anywhere: look around the place in the picture that is nearest
            s.first = s.recent = s.origin
            s.px, s.py = s.inside(s.px, s.py, 0)
        return s.result(first, recent)

    def follow_on(s, dx, dy):
        """Where a subject that is not seen would be by now if it went on as before."""
        if s.ahead:
            s.ahead = tuple(int(v + d + c * s.dt / 1024) for v, d, c in zip(s.ahead, (dx, dy), s.course))
            if s.adrift or s.inside(*s.ahead, 0) != s.ahead:
                s.ahead = None

    def stood_still(s, sure):
        """Has it stood in a scene whose movement is clear, as far as is known?"""
        return (sure and s.scene.rich and s.scene.quality >= s.t.clean and s.own <= 4 * SUB and max(map(abs, (*s.steady, s.vx, s.vy))) <= 4 * SUB and
                not (s.walked >= 4 and max(map(abs, s.course)) > s.t.standing * SUB))

    def in_the_blur(s, sure, time):
        """A fast turn blurs the subject so much that it does not look like itself. If it stood in the scene until now, it still does."""
        t = s.t
        return s.stood_still(sure) and not s.plain and time - s.sure_at <= t.briefly and time - s.turned <= t.briefly // 2

    def stands(s, sure):
        """Fine leaves and grass look different in every frame. If the subject has stood in the scene until now, and looks like itself where that
        puts it once this is allowed for, but not all around, it still stands there."""
        t = s.t
        if not sure or s.plain or s.blob.r or s.adrift or s.walked >= 4 and max(map(abs, s.course)) > t.standing * SUB:
            return False
        if s.tones.r and not (s.scene.rich and max(map(abs, s.steady)) <= 3 * SUB // 2 and max(abs(s.vx), abs(s.vy)) <= 2 * SUB):
            return False
        c = s.joint(s.first, s.ex, s.ey, 6, True)[0]
        rim = (int(c[[0, -1]].sum()) + int(c[1:-1, [0, -1]].sum())) // (4 * (len(c) - 1))
        here = int(c[4:-4, 4:-4].min())
        return here <= (t.loose if s.gap <= t.search_after else t.loose // 2) and rim - here >= t.beside

    def believed(s, x, y, dx, dy):
        """A subject that moved through the scene is not a spot of its tone that stands still in it (a dark gap in the leaves). So a
        spot away from where it should be has to move on like the subject first, and one that stands still is let go again."""
        (wx, wy), trial, s.trial = s.steady, s.trial, (x, y)
        speed = max(abs(wx), abs(wy))
        if speed < 5 * SUB // 2:                # it stood still: elsewhere there is another thing of its tone, unless it looks like the subject
            if s.blob.r or max(abs(x - s.ex - s.vx), abs(y - s.ey - s.vy)) <= max(16 * SUB, s.tones.r * blob.CELL) or not s.known:
                return True
            return s.look_around(x, y, 4)[1] <= s.t.lock_first
        if trial:
            mx, my = x - trial[0] - dx, y - trial[1] - dy       # its movement against the scene since the last frame
            still = 4 * (mx * wx + my * wy) < wx * wx + wy * wy
            s.still = min(s.still + 1, 6) if still else max(s.still - 1, 0)
        if s.still >= 3:
            if s.still == 3 and s.ghost:
                s.ex, s.ey = s.ghost[0] - wx, s.ghost[1] - wy      # go on from where it was last seen moving
            s.vx, s.vy = wx, wy
            return False
        if s.gap <= 100 and max(abs(x - s.ex - s.vx), abs(y - s.ey - s.vy)) <= max(6 * SUB, s.tones.r * blob.CELL // 2) + speed // 2:
            return True
        s.agreed = s.agreed + 1 if trial and max(abs(mx - wx), abs(my - wy)) <= 3 * speed // 4 else 0
        return s.agreed >= 2

    def accept(s, x, y, time):
        """Seen as a spot before plain surroundings: the looks are not needed."""
        s.sure_at, s.own = time, 0
        n = s.unseen + 1                        # a place found again after a gap says little about the last frame's movement
        new = max(n, 2)
        s.vx, s.vy = s.vx + int(x - s.ex - s.vx) // new, s.vy + int(y - s.ey - s.vy) // new
        s.ux, s.uy = s.ux + int(x - s.px - s.ux) // new, s.uy + int(y - s.py - s.uy) // new
        s.px, s.py, s.unseen, s.seen_at, s.state, s.changed, s.kept_for = int(x), int(y), 0, time, LOCKED, 0, 0
        return s.result(0, 0)

    def inside(s, x, y, beyond):
        return min(max(int(x), s.side * SUB - beyond), (640 - s.side) * SUB + beyond), min(max(int(y), s.band * SUB - beyond), (480 - s.band) * SUB + beyond)

    read = 0, 0                                 # readings of its distance so far; the last one, larger is nearer, 0 at infinity
    lens, depth = None, 5                       # where the lens is now, as the distance, if that is known; a depth of field
    grows = True                                # for tests: False as before

    def lens_off(s):
        """Is the lens known to be so far from the subject that it is blurred?"""
        return s.lens is not None and abs(s.read[1] - s.lens) > grown.OFF * s.depth

    def grow(s):
        """The subject's size, and looks of it as large as it is now: they are compared at one size only."""
        if not s.size.step(s.pyramid, s.time, s.px, s.py, s.state == LOCKED, 0 < max(s.blob.r, s.tones.r) < 8, *s.read, s.lens_off()):
            return
        now = s.size.total
        if s.state != LOCKED and (not grown.AFTER_BLUR or s.learned or s.gap > 100 or s.gone >= 3 or s.inside(s.px, s.py, 0) != (s.px, s.py)):           # perhaps it doesn't look like itself because it has grown, or become smaller
            x, y = s.px + s.size.off[0], s.py + s.size.off[1]
            again = s.size.again and s.size.soft < 2 and s.size.steady >= AGAIN           # by a look from before a blur: its own are perhaps from behind it
            if not again and (16 * now <= 17 * s.learned and 17 * now >= 16 * s.learned or s.size.steady < max(s.unseen, 3)) or s.size.cost > 80 or s.gone >= 3 or s.inside(x, y, 0) != (x, y):         # left behind, or outside of the picture: that stays so
                return
            s.px, s.py = x, y
            if grown.AFTER_BLUR:
                s.size.off = 0, 0
            s.state, s.unseen, s.seen_at, s.sure_at, s.learned = LOCKED, 0, s.time, s.time, 0
            s.first = s.recent = Look(s.pyramid, s.px, s.py, s.light)          # the rest in the next frame: with a search in this one it would be too much
            return
        if s.gap <= 100 and s.size.steady >= 3 and s.size.soft < 2 and not 8 * s.learned < 9 * now < 10 * s.learned:
            s.first = s.recent = Look(s.pyramid, s.px, s.py, s.light)
            s.state, s.unseen, s.seen_at = LOCKED, 0, s.time                   # just found again by its size: its spots are as large as before, and not seen
            if not 4 * s.known_at < 5 * now < 6 * s.known_at:                  # else what it looked like at the press is kept, in case this is something else
                s.origin, s.known_at = s.first, now
            s.renewed, s.changed, s.learned_from, s.learned = s.time, 0, s.learned, now
            if s.blob.r:
                s.blob = blob.Blob(s.pyramid, s.px, s.py)
            if s.tones.r:
                s.tones_light = s.light
                s.tones = blob.Tones(s.pyramid, s.px, s.py, s.blob)
            if now > s.learned_from:           # as large as a spot can be: its looks are better from now on
                for spot in s.blob, s.tones:
                    if spot.r >= blob.SIZES[-1]:
                        spot.r = 0
            if now > 2 * grown.ONE:
                s.grain = None

    def result(s, first, recent, shows=True):
        if s.last is not None and s.state == LOCKED and not s.blob.r:
            s.gone = min(s.gone + 1, 6) if s.left() else max(s.gone - 1, 0)
            if s.gone >= 3:
                s.state = ANCHORED
        s.px, s.py = s.inside(s.px, s.py, 320 * SUB)        # a swing may take it out and bring it back
        x, y = s.inside(s.px, s.py, 0)
        if (x, y) != (s.px, s.py) and s.state == LOCKED:
            s.state = ANCHORED
        if s.grows and shows:
            s.grow()
            x, y = s.inside(s.px, s.py, 0)
        for what, x_ in (('scene', s.scene.ops), ('blob', s.blob.ops), ('tones', s.tones.ops)):
            s.count(what, int(x_))
        drawn = s.square.step(s.time, x, y, s.state == LOCKED, *map(int, s.shift), s.size.total)
        return Result(x / SUB, y / SUB, s.state, drawn, first, recent, sum(s.spent.values()) + cost.FRAME)

@dataclasses.dataclass
class Result:
    x: float; y: float
    state: int
    drawn: shown.Shown          # the square on the screen
    first: int; recent: int     # differences from the two looks
    instructions: int           # estimate, cost.py
    @property
    def lost(s):
        return s.state != LOCKED
