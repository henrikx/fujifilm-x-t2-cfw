#!/usr/bin/env python3
"""One combined improvement around the original follower and focus point choice.

Parts, each switchable (a tuple of names):
  look      a match must resemble the subject as it looked at the start. A second, slowly renewed look finds its exact place
  distance  the looks are taken anew when the subject has gradually come closer or gone away: its size in the picture is another then
  wait      focus point choice: the follower's point; without a reading there that fits the subject's distance only a point beside
            it that does, or the focus stays (class Wait, a prevention for ultratrack/sim/point_choice.py)
  restart   after a loss search wider in growing steps for a place that passes the first look, instead of the original's
            restart on the last chosen point
  movement  the search starts where the movement of the whole picture puts the subject (variants.Movement)
  near      a match away from there must look better, the more the farther; what is still near grows with the time since the
            last match and with the movement. If the subject is seen at the expected place, nothing far from it is searched
  take      if the original finds nothing that may be used, but the look sees the subject near the expected place, it is taken there (after a loss: where the wide search saw it)
  unseen    while the subject is lost its box, and the window of the focus points, stay at the expected place inside the picture
  speed     the subject's own movement against the scene goes on for a short time when it is lost. Nothing is learnt from a jump
  peak      near the expected place a match may differ more from the look if it stands out from what is around it
  centre    in the look the middle quarter counts more: that is where the user put the point, and a small subject fills no more

Everything works from what the camera has: the reduced live images, the follower's result and the points' distances.
Python around unmodified original code; no ARM patch.
"""
import os, struct, sys
import numpy as np
from unicorn import UC_HOOK_CODE
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chase, session, variants
import point_choice as pc

ALL = 'look', 'distance', 'wait', 'restart'
MOVE = ALL + ('movement',)
PARTS = MOVE + ('near', 'take', 'unseen', 'speed', 'centre', 'peak')
DEPTH = pc.DEPTH

LIMIT = .68             # largest difference of a match from the first look, relative to the look's contrast. A fast turn's blur makes .65
LEARNT = .62            # the same for a match from which the renewed look learns
FOUND = .5              # the limit while the subject is lost. Of places on a background, up to one in ten passes LIMIT, none this
CLEAR = .25             # a match that looks no more different than this is the subject for sure
STALE = 1000            # ms without a match under FOUND after which only such a one will do
DOUBT = 200             # ms without a match under FOUND after which the subject is also looked for elsewhere
ALIKE = .12             # a match looks as usual up to this difference, and up to twice the usual one
RENEW, MOST = 180, .5   # the renewed look moves by 1/180 per ms towards each match it learns from, at most by half
USUAL = 250             # ms up to the last good match in which the differences count as usual
SHARPEN = 400           # ms after a press in which a sharper first look is still learnt: the focus scan makes the picture sharp only then. ASSUMED
CLOSER = .05            # the looks are taken anew when the subject's distance has changed by this share: so has its size in the picture
JUMP = 4                # depths of field that count as a jump of the distance
STEPS = (0, 160), (100, 240), (250, 360), (500, 800)    # ms since the last match, reach of the wide search (640 wide pixels)
NEAR, PER_MS, PER_MOVE = 16, 1 / 16, 1 / 8      # near is within this many pixels, more per ms since the last match and per pixel of movement and of its change
FAR = .2                # what 100 pixels beyond that cost, as a difference
SAME = .1               # a place looks better than the expected one only by more than this: less is noise
BETTER = .1             # in doubt, or after a jump, a place elsewhere must look this much better than the present match: a lookalike does not
SLOW = 4                # how slowly the own movement follows the last frames
AHEAD = 800             # ms for which the subject's own movement is carried on
STANDS, AROUND = .55, 12        # a place stands out if it differs from the look by less than this share of what the places this many pixels beside it do
MOST_OUT = .8           # but never by more than this
BRIEF = 100             # ms without a match after which the subject counts as lost; until then nothing is searched wider or judged more strictly
TAKEN = 50000           # score written for a place the original did not find: about that of a frame with some blur
FAST, SMEARED = 2, .8   # from this movement of the picture on, pixels per ms, a match at the expected place may differ as much: a turn's blur
CLOSE = 48              # this far around the expected place the subject is looked for at once when the last match was none or a poor one, 640 wide
RUN, MOVES = 120, 8     # and so far when the last match was good, if the picture moves by at least so much from frame to frame
INNER = 8               # weight of a pixel in the middle half (each way) of the look against one of its edge
SEARCH, BESIDE = 32, 16 # how far the original may search, working pixels (it does 60): alone in a frame, and in one in which our wide search ran
APART, SPOT = 48, 24    # what looks like the subject at least so far from it is something else, and nothing this near to that is the subject, 640 wide
WATCH, REMEMBERED = 250, 2000   # ms between two looks around for such things while the subject is seen; ms for which they are remembered
DEAREST = .2            # the most a place can cost: a subject that ran away is found again where it looks right
LITTLE = 20             # a frame in which it searches less has time for a look around (watch)

class Light:
    """How bright the light is against the start: from frame to frame, on the part of the picture both frames show. The mean
    of the whole picture would also change when the camera turns towards the sky."""
    STRIP = 20              # columns, 160 wide
    KEEP = 8                # the picture is compared with an older one until it has moved so far, 160 wide pixels: compared with the last one,
                            # less than half a pixel per frame would count as no movement, and less than 1 % as no change of light
    EMPTY, WAIT = 4, 500    # a picture with less than a quarter of the last one's contrast (black, white) tells nothing for up to so many ms
    BAD = .6                # more than this left of the picture's contrast by the best movement: perhaps no measurement at all (a flash, a hand
                            # before the lens). A fast turn's blur leaves up to .8, so it is used, but the picture before is kept: if that
                            # explains one of the next ones better than the last one does, what was measured in between was nothing

    def __init__(s, band):
        s.rows, s.level, s.shift, s.before = slice(band // 4 + (band > 0), (480 - band) // 4), 1., (0, 0), (0, 0)
        s.last, s.far, s.then = None, (0, 0), 1.        # the older picture, how far this one has moved from it, and the level then
        s.contrast, s.empty = 0., None                  # of the last picture that was used; time of the first empty one since
        s.back = 0, 0                                   # what must be added to the movement of earlier frames, 640 wide: it was none
        s.trusted = None                                # (last, far, then, movement since, time) from before the first doubtful measurement

    @classmethod
    def moved(cls, a, b):
        """Movement (x, y) of the content from a to b, 160 wide. The rows are compared only in the strips of columns that both show: after a
        jump of a third of the picture the rest is something else, and with other brightness on top the rows go wrong."""
        shift, limit = variants.Movement._shift, variants.Movement.LIMIT
        x = shift(a.mean(0), b.mean(0), limit[0])
        n, d = a.shape[1] // cls.STRIP, round(x / cls.STRIP)
        a, b = (v.reshape(len(v), n, cls.STRIP).mean(2) for v in (a, b))
        return x, shift(a[:, max(0, -d):n - max(0, d)].mean(1), b[:, max(0, d):n - max(0, -d)].mean(1), limit[1])

    @staticmethod
    def spread(profile):
        return float(np.abs(profile - profile.mean()).mean())

    @classmethod
    def left(cls, a, b, axes):
        """What this movement leaves unexplained, as a share of the contrast; of rows and columns the worse."""
        out = []
        for k, d in ((0, axes[0]), (1, axes[1])):
            u, v = a.mean(k), b.mean(k)
            u, v = u[max(0, -d):len(u) - max(0, d)], v[max(0, d):len(v) - max(0, -d)]
            out.append(cls.spread(u - v) / (cls.spread(v) + 1))
        return max(out)

    def new_frame(s, image, small=None, time=0):
        small = chase.scale_image(chase.to_ycc(image), 160).astype(np.float32) if small is None else small
        now, s.back = small[s.rows, :, 0], (0, 0)
        contrast = s.spread(now.mean(0)) + s.spread(now.mean(1))
        if s.last is None:
            s.last, s.contrast = now, contrast
            return
        if s.EMPTY * contrast < s.contrast:
            s.empty = time if s.empty is None else s.empty
            if time - s.empty < s.WAIT:
                s.before, s.shift = s.shift, (0, 0)
                return
        s.empty, s.contrast = None, contrast
        if s.trusted and time - s.trusted[-1] > s.WAIT:
            s.trusted = None
        axes = s.moved(s.last, now)
        left = s.left(s.last, now, axes)
        if s.trusted:
            last, far, then, gone, _ = s.trusted
            before = s.moved(last, now)
            if s.left(last, now, before) < min(left, s.BAD):
                s.last, s.far, s.then, s.trusted, s.back = last, far, then, None, tuple(-v for v in gone)
                return s.measured(now, before)
        elif left > s.BAD:
            s.trusted = s.last, s.far, s.then, (0, 0), time
        s.measured(now, axes)
        if s.trusted:
            s.trusted = *s.trusted[:3], tuple(np.add(s.trusted[3], s.shift)), s.trusted[4]

    def measured(s, now, axes):
        a, b = s.last, now
        for k, d in zip((1, 0), axes):
            n = a.shape[k]
            a, b = a.take(range(max(0, -d), n - max(0, d)), k), b.take(range(max(0, d), n - max(0, -d)), k)
        s.before, s.shift, s.far = s.shift, tuple(4 * (d - e) for d, e in zip(axes, s.far)), axes
        k = (b.mean() + 1) / (a.mean() + 1)
        s.level = s.then * (k if abs(k - 1) > .01 else 1)       # below that it is noise and rounding
        if max(map(abs, axes)) >= s.KEEP:
            s.last, s.far, s.then = now, (0, 0), s.level

    def matched(s):
        """The subject was found: its place no longer hangs on earlier measurements."""
        s.trusted = None

    def reset(s):
        """From here on the light counts as 1."""
        s.then, s.level = s.then / s.level, 1.

class Moved(variants.Movement):
    """Movement of the picture since the last match, through every restart. variants.Movement forgets it when the original stops."""
    def __init__(s, band):
        super().__init__()
        s.light = Light(band)

    def moved_on(s, image, small, time=0):
        s.light.new_frame(image, small, time)
        return np.add(s.light.shift, s.light.back)

    def new_frame(s, camera, image, small=None):
        s.total = s.total + s.moved_on(image, small, camera.now)

    def matched(s):
        s.total = np.zeros(2)
        s.light.matched()

GREY = np.array((0, 128, 128), np.float32)
SEARCHED = 0x189e1e0    # in 0x189d77c: every way through the main search ends here; state +0x20 holds its score

class Look:
    """32 x 32 pixels of the 640 wide image: 16 x 16 at 320 wide, and 8 x 8 at 160 wide for the wide search."""
    N = 16
    light = 1., 1.          # change of the light since the look was taken, as a range with 1: a patch may differ by as much
    band = 0                # black rows above and below the picture, 640 wide

    def __init__(s, patch, inner=1):
        s.patch, s.inner = patch, inner
        s.weights = np.full((s.N, s.N), 1., np.float32)
        s.weights[s.N // 4:-s.N // 4, s.N // 4:-s.N // 4] = inner
        s.weights /= s.weights.sum()
        s.mean = s.average(patch)
        s.contrast = s.spread(patch) + 4                    # 4: about what noise alone makes of a plain subject
        s.detail = patch[..., 0] - s.mean[0]
        s.small = patch[..., 0].reshape(8, 2, 8, 2).mean((1, 3)) - s.mean[0]

    def average(s, patch):
        return np.tensordot(s.weights, patch, 2)

    def spread(s, patch):
        return float(np.sqrt((s.weights * (patch[..., 0] - s.average(patch)[0]) ** 2).sum()))

    @classmethod
    def at(cls, image, x, y, band=0):
        """The patch around (x, y), moved inside the picture if necessary. image: 320 wide, float."""
        h, w = image.shape[:2]
        i, j = (int(min(max(np.floor((v - cls.N + 1) / 2), a), n - a - cls.N)) for v, n, a in ((x, w, 0), (y, h, -(-band // 2))))
        return image[j:j + cls.N, i:i + cls.N]

    @classmethod
    def of(cls, image, x, y, band=0, inner=1):
        look = cls(cls.at(image, x, y, band).copy(), inner)
        look.band = band
        return look

    def gain(s, mean):
        """The part of a patch's difference in brightness that the whole picture shows too."""
        return np.clip(mean[..., 0] / max(s.mean[0], 1), *s.light)

    def tone(s, mean, gain):
        """Difference in brightness (12 % is free) and in colour."""
        d = np.abs((mean - GREY) / gain[..., None] + GREY - s.mean)
        return .5 * (np.maximum(d[..., 0] - .12 * s.mean[0], 0) + d[..., 1] + d[..., 2])

    def best(s, image, x, y, reach=4):
        """(smallest difference within `reach` pixels of (x, y), the patch there, its place)"""
        out, (h, w), top = [], image.shape[:2], 2 * -(-s.band // 2)
        half = s.N                                          # of the patch, 640 wide. No place nearer to the edge has a patch of its own
        for dx in range(-reach, reach + 1, 2):
            for dy in range(-reach, reach + 1, 2):
                at = min(max(x + dx, half), 2 * w - half), min(max(y + dy, top + half), 2 * h - top - half)
                p = s.at(image, *at, s.band)
                m = s.average(p)
                g = s.gain(m)
                out.append((((s.weights * np.abs((p[..., 0] - m[0]) / g - s.detail)).sum() + s.tone(m, g)) / s.contrast, len(out), p, at))
        d, _, patch, place = min(out)
        return float(d), patch, place

    def difference(s, image, x, y):
        return s.best(image, x, y)[0]

    def exact(s, image, x, y):
        """The difference at (x, y) itself."""
        return s.best(image, x, y, 0)[0]

    def stands_out(s, image, x, y):
        d, _, (x, y) = s.best(image, x, y)
        if d > MOST_OUT:
            return False
        return d <= STANDS / 4 * sum(s.exact(image, x + a * AROUND, y + b * AROUND) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    def scan(s, image, x, y, reach, count=3, odd=None):
        """The `count` best places within `reach` of (x, y), 160 wide image; centres in 640 wide pixels, best first.
        odd: only every second row is tried, the odd or the even ones; what lies between is as near as best() looks around."""
        h, w = image.shape[:2]
        top = s.band // 4 + (s.band > 0)
        x0, x1 = (int(min(max(v / 4 - 4, 0), w - 8)) for v in (x - reach, x + reach))
        y0, y1 = (int(min(max(v / 4 - 4, top), h - top - 8)) for v in (y - reach, y + reach))
        v = np.lib.stride_tricks.sliding_window_view(image[y0:y1 + 8, x0:x1 + 8], (8, 8), (0, 1))     # rows, columns, 3, 8, 8
        full, tried = np.full(v.shape[:2], np.inf, np.float32), slice(None) if odd is None else slice((y0 + odd) % 2, None, 2)
        v = v[tried]
        k = 4 * s.weights[::2, ::2]
        mean = np.tensordot(v, k, 2)
        g = s.gain(mean)
        d = (k * np.abs((v[:, :, 0] - mean[:, :, :1, None]) / g[..., None, None] - s.small)).sum((2, 3)) + s.tone(mean, g)
        full[tried] = d
        d, out = full, []
        for _ in range(count):
            j, i = np.unravel_index(d.argmin(), d.shape)
            if not np.isfinite(d[j, i]):
                break
            out.append(((x0 + i + 4) * 4, (y0 + j + 4) * 4))
            d[max(j - 4, 0):j + 5, max(i - 4, 0):i + 5] = np.inf
        return out

class Looks:
    """The first look and the slowly renewed one."""
    def __init__(s, first):
        s.first = s.recent = first
        s.distance = None           # of the subject when the first look was taken
        s.level = s.base = 1.       # of the light when the renewed and the first look were taken

    def lit(s, level):
        """The light is this much brighter than at the start."""
        for look, k in (s.recent, level / s.level), (s.first, level / s.base):
            look.light = min(k, 1.), max(k, 1.)

    def renewed(s, level, share):
        s.level += (level - s.level) * share

    def forget(s):
        """What the renewed look has learnt was not the subject."""
        s.recent, s.level = s.first, s.base

    def fits(s, image, x, y, limit=LIMIT):
        return s.first.difference(image, x, y) <= limit

    def accept(s, image, x, y, level=1., learning=False, ms=33):
        """Renew the second look from an accepted match, if it still resembles the first. ms: since the match before."""
        patch, d = s.recent.best(image, x, y)[1], s.first.difference(image, x, y)
        if learning and d <= FOUND and s.first.spread(patch) + 4 > 1.05 * s.first.contrast:     # sharper; a turn only smears it. Up to FOUND:
            # a background just beside the subject passes LIMIT, and would be the subject for ever
            new = Look(patch.copy(), s.first.inner)
            new.band = s.recent.band
            s.first = s.recent = new
            s.level = s.base = level
        elif d <= LEARNT:
            share = min(ms / RENEW, MOST)
            new = Look(s.recent.patch + (patch - s.recent.patch) * share, s.recent.inner)
            new.band, new.light = s.recent.band, s.recent.light
            s.recent = new
            s.renewed(level, share)

class Vote:
    """The subject's recent distance: the readings at the last accepted matches."""
    MEMORY = 1000                                   # ms
    ENOUGH = 4                                      # readings that tell a speed
    APART = 25                                      # ms between two that are kept: 7 of them cover 200 ms at any rate
    depth = DEPTH                                   # of field, in the units of the distances: +0x30 of the camera's record

    def __init__(s):
        s.seen, s.odd, s.leapt = [], [], False

    def expected(s, time):
        """(distance now, how far it may be off) or None. The subject's own speed is allowed for."""
        s.seen = [v for v in s.seen if time - v[0] <= s.MEMORY]
        if not s.seen:
            return None
        t, d = np.array(s.seen[-7:], float).T
        speed = 0.
        if len(t) >= s.ENOUGH:
            half = len(t) // 2
            way = np.median(d[-half:]) - np.median(d[:half])
            speed = way / (np.median(t[-half:]) - np.median(t[:half])) if abs(way) >= 1 * s.depth else 0.      # less is noise
        return np.median(d[-3:]) + speed * (time - np.median(t[-3:])), 1 + abs(speed) * (time - t[-1]) / s.depth

    def jumped(s, time, distance):
        e = s.expected(time) if distance is not None else None
        return e is not None and abs(distance - e[0]) > (JUMP - 1 + e[1]) * s.depth

    def accept(s, time, distance):
        """A reading at an accepted match. One that does not fit counts only when three in a row do not: the distance has changed."""
        if distance is None:
            return
        s.odd = s.odd + [(time, distance)] if s.jumped(time, distance) else []
        if not s.odd:
            s.add(time, distance)
        elif len(s.odd) == 3:
            steps = np.diff([d for _, d in s.odd]) / s.depth
            s.leapt = not (min(steps) > .8 or max(steps) < -.8)     # else it goes on moving: the same subject, nearer or farther
            s.seen, s.odd = s.odd, []

    def add(s, time, distance):
        if len(s.seen) > 1 and time - s.seen[-2][0] < s.APART:
            s.seen.pop()
        s.seen.append((time, distance))

class Guard:
    """The follower's side: a prototype for GuardedCamera (interface of ultratrack/sim/variants.py)."""
    def __init__(s, parts):
        s.parts, s.rejected, s.found_far = parts, 0, 0
        s.reset()

    movement = None
    pace, then = 0., None       # movement of the picture, pixels per ms; time of the last frame
    swung = -np.inf             # when it last was a fast one
    scans = 0                   # wide searches so far: each tries every second row, by turns
    here = np.inf               # difference of the present match from the first look
    radius = SEARCH             # how far the original may search in this frame, working pixels
    scanned = False             # our wide search ran in this frame
    doubted = False             # during a wide search although something is followed

    def reset(s):
        s.looks, s.vote, s.alike, s.matched, s.good, s.readings = None, Vote(), [], None, None, (None, {})
        s.unread = []               # (time, distance) at the last match: used at the next one, as the camera's AF task tells it only when the follower is done with the frame
        s.place, s.sure_of_it, s.speed, s.lost, s.missed = None, False, np.zeros(2), False, False
        s.jumped = False            # the last match was away from the expected place, or one since then, and none was CLEAR yet: nothing is learnt

        s.rivals, s.watched = [], -np.inf       # places of things that look like the subject, and when they were looked for
        s.shaken = False            # the movement since the last match may be measured wrongly

    def watch(s, camera, x, y):
        """The subject is at (x, y): whatever else looks like it now is not it, and is not taken for it when the subject is lost."""
        first = s.looks.first
        s.scans += 1
        found = [first.best(s.image, *p)[::2] for p in first.scan(s.small, x, y, chase.W, 5, odd=s.scans % 2)]
        s.rivals = [np.array(p, float) for d, p in found if d <= FOUND and np.hypot(*np.subtract(p, (x, y))) >= APART]
        s.watched = camera.now

    def rival(s, camera, x, y):
        ms = camera.now - s.watched
        return ms <= REMEMBERED and any(np.hypot(*(v - (x, y))) < min(SPOT + ms / 8, APART) for v in s.rivals)

    def measured(s, time, points):
        """The AF readings of this frame: {point: (quality, position)}, only the points of the current window."""
        s.readings = time, points

    def new_frame(s, camera, image):
        s.band = chase.BANDS[camera.picture]
        y = chase.add_bands(image, camera.band, s.band)
        s.image, s.small = (chase.scale_image(y, w).astype(np.float32) for w in (320, 160))
        s.movement = s.movement or Moved(s.band)
        s.movement.new_frame(camera, image, s.small)
        s.pace, s.then = 0. if s.then is None else float(np.hypot(*s.movement.light.shift)) / max(camera.now - s.then, 1), camera.now
        s.swung = camera.now if s.pace >= FAST else s.swung
        light = s.movement.light
        s.rivals = [v + light.shift + light.back for v in s.rivals]
        s.shaken = s.shaken or light.trusted is not None or light.empty is not None or any(light.back)
        if s.looks:
            s.looks.lit(s.level())

    def inner(s):
        return INNER if 'centre' in s.parts else 1

    def level(s):
        return float(np.clip(s.movement.light.level, .4, 2.5))

    def started(s, camera, chosen):
        """The look is kept through the original's restarts after a loss, and renewed when the user's point is used."""
        if s.looks is None or chosen:
            readings = s.readings
            s.reset()
            s.readings = readings
            s.looks = Looks(Look.of(s.image, *camera.starts[-1][1], s.band, s.inner()))
            s.movement.light.reset()
            s.pressed = camera.now
            s.good = camera.now
            s.watch(camera, *camera.starts[-1][1])
        s.matched, s.place, s.sure_of_it, s.missed = camera.now, np.array(camera.starts[-1][1], float), True, False
        s.movement.matched()

    def distance(s, camera, x, y):
        time, points = s.readings
        q, d = points.get(session.nearest_point(x, y), (2, 0)) if time is not None and int(round(time)) == camera.now else (2, 0)
        return d if q < 2 else None

    def expected(s, camera):
        """Where the subject should be: the last match, moved with the picture and by its own speed if those parts are on."""
        x = s.place + (s.movement.total if 'movement' in s.parts else 0)
        if 'speed' in s.parts:
            x = x + s.speed * min(camera.now - s.matched, AHEAD)
        return s.inside(x) if 'unseen' in s.parts else x

    def inside(s, x):
        return np.clip(x, (16, s.band + 16), (chase.W - 16, chase.H - s.band - 16))

    def wide(s, camera, reach=None):
        """The best place in reach that passes the first look, or None. Reach and cost go by the time since the last good match:
        after a loss, or while what is followed only just passes. That is left only for a place that looks better by BETTER."""
        reach = reach or max(r for t, r in STEPS if camera.now - (s.good if s.doubted else s.matched) >= t)
        x, y = s.expected(camera)
        s.scans += 1
        found = [s.looks.first.best(s.image, *p)[::2] for p in s.looks.first.scan(s.small, x, y, reach, odd=s.scans % 2)]
        others = [p for d, p in found if s.rival(camera, *p)]
        for k, v in enumerate(s.rivals):                # it may walk: its place is where it was seen last
            s.rivals[k] = next((np.array(p, float) for d, p in found if d <= FOUND and p in others and np.hypot(*(v - p)) < APART), v)
        d, p = min(((d + s.away(camera, *p), p) for d, p in found if p not in others), default=(np.inf, None))
        return p if d <= (min(FOUND, s.here - BETTER) if s.doubted else FOUND) else None

    def away(s, camera, x, y):
        """What it costs that (x, y) is not where the subject should be."""
        if 'near' not in s.parts:
            return 0.
        off = np.hypot(*np.subtract((x, y), s.expected(camera)))
        return min(FAR / 100 * max(off - s.allowance(camera), 0), DEAREST)

    def out(s, camera, x, y):
        """Near the expected place it stands out in one of the looks: enough to stay on it, not to learn from it (taken)."""
        return 'peak' in s.parts and not s.lost and s.away(camera, x, y) == 0 and any(l.stands_out(s.image, x, y) for l in {id(l): l for l in (s.looks.first, s.looks.recent)}.values())

    def allowance(s, camera):
        now, last = s.movement.light.shift, s.movement.light.before
        return NEAR + PER_MS * (camera.now - (s.good if s.doubted else s.matched)) + PER_MOVE * (np.hypot(*now) + np.hypot(*np.subtract(now, last)))

    def search(s, camera, deliver):
        lost, place = s.missed, None
        lost = lost and not ('take' in s.parts and camera.now - s.matched <= BRIEF)
        s.near, s.lost = s.expected(camera), lost
        if 'restart' in s.parts:
            s.doubted = not lost and camera.now - s.good > DOUBT
            s.scanned = lost or s.doubted and not s.scanned and not s.ran_on()      # in doubt by turns with the original's full search
            if s.scanned:
                place = s.wide(camera)
            s.doubted = False
            if place is not None and not lost:      # what was followed was not it
                s.near, s.lost = np.array(place, float), True
                s.looks.forget()
        if place is None and not s.scanned and not lost and 'peak' in s.parts:
            place = s.beside(camera)
        s.sighted = place
        camera.asked = s.accepts if 'look' in s.parts else None
        s.go(camera, deliver, place)
        camera.asked = None
        r = camera._result()
        s.missed = r.lost or r.score >= chase.NO_SCORE      # in frame task modes 7 and 8 the original's count of lost frames stays 0
        s.sure_of_it = not s.missed
        if not s.missed:
            s.taken(camera, r)
        elif 'unseen' in s.parts:
            s.hold(camera)

    def beside(s, camera):
        """The subject is not seen at the expected place, because the movement of the picture was measured badly: it is looked for around
        there with the look. The original's search alone reaches only SEARCH far, and in blur or among leaves it takes something else."""
        first, light, place = s.looks.first, s.movement.light, None
        if camera.now - s.swung <= BRIEF and (s.missed or s.here > FOUND):      # in or just after a fast turn, and the last match was none or a poor one
            d, _, p = first.best(s.image, *s.near, reach=8)
            if d > FOUND:
                p = place = s.wide(camera, CLOSE)
                s.scanned = True
            s.near = s.near if p is None else np.array(p, float)
        if place is None and not s.scanned and s.here <= LIMIT and not s.missed and min(
                l.best(s.image, *s.near, reach=8)[0] for l in (s.looks.recent, first)) > FOUND:
            d, _, p = first.best(s.image, *s.inside(s.near + np.subtract(light.before, light.shift)), reach=8)      # as if it had moved on as before
            if d <= FOUND:
                place = p
            elif np.hypot(*light.shift) >= MOVES:       # in a still picture it would find what looks alike before what runs
                place = s.wide(camera, RUN)
            s.near = s.near if place is None else np.array(place, float)
        return place

    def ran_on(s):
        """What is followed looked right, but not at the expected place any more: it moves, and only the original's full search follows it."""
        return s.here <= FOUND and s.looks.recent.best(s.image, *s.near, reach=8)[0] > FOUND

    def hold(s, camera):
        """Show the box where the subject should be. The original's own last match, at RECTS + 32, is not touched."""
        x, y = (int(v) for v in s.expected(camera))
        for k, v in enumerate((x - 15, y - 15, x + 15, y + 15) * 2):
            camera.write(chase.RECTS + 4 * k, 'i', v)
        camera.focus_point = session.nearest_point(x, y)

    def accepts(s, camera, x, y, score):
        """Asked between the original's search and its use of the best place, (x, y): may it be used, or another place that must be."""
        if s.unseen():
            return False
        if 'near' in s.parts and s.stays(camera, x, y):
            return s.near
        ok = s.passes(camera, x, y)
        if not ok and s.smeared(camera):
            return s.near
        s.rejected += not ok
        return bool(ok)

    def smeared(s, camera):
        """A fast turn has blurred the subject beyond recognition for a frame or two, but nothing speaks against it where the movement of
        the picture puts it. That very place is used, not what the search found: in the blur it may be 20 pixels beside."""
        return 'peak' in s.parts and not s.lost and s.pace >= FAST and s.looks.fits(s.image, *s.near, SMEARED)

    def unseen(s):
        """Lost, and the wide search does not see it either."""
        return s.lost and s.sighted is None and {'look', 'restart', 'movement'} <= set(s.parts)

    def takes(s, camera):
        """The original found nothing that may be used: the place where the look sees the subject, or False."""
        if 'take' not in s.parts:
            return False
        if s.lost:
            return s.sighted if s.sighted is not None else False
        d, _, p = s.looks.recent.best(s.image, *s.near, reach=8)
        return p if s.passes(camera, *p) else s.near if s.smeared(camera) else False

    def stays(s, camera, x, y):
        """The subject is seen at the expected place, so that one may be used, and what was found does not look better by what it
        costs. For the choice between the two both looks are asked: the first one notices a subject that slowly walks away from there.
        Against a place far away each counts at its best within 4 pixels: on fine detail two pixels beside the right place make .5 out of .2."""
        away, looks = s.away(camera, x, y), (s.looks.first, s.looks.recent)
        here, there = (sum(l.best(s.image, *p, 4 if away else 0)[0] for l in looks) / 2 for p in (s.near, (x, y)))
        return (here <= FOUND or s.out(camera, *s.near)) and here <= there + SAME + away and s.passes(camera, *s.near)

    def go(s, camera, deliver, place):
        """The original search, from `place` if there is one."""
        if place is not None:
            s.found_far += 1
            s.start_at(camera, deliver, place, 'near' in s.parts)
        elif s.unseen():                                # what it finds is refused, so it need not search: that is most of its work
            s.start_at(camera, deliver, s.near, True, 1)
        elif 'movement' in s.parts:
            p0 = s.expected(camera)
            d, _, p = s.looks.recent.best(s.image, *p0, reach=8)
            if 'look' in s.parts and (d <= FOUND or s.out(camera, *p)):
                s.start_at(camera, deliver, p, 'near' in s.parts and d <= (CLEAR if s.jumped else max(ALIKE, 2 * s.usual(FOUND / 2))))
            else:
                s.start_at(camera, deliver, p0)
        else:
            deliver()

    def start_at(s, camera, deliver, place, seen=False, reach=None):
        """Start the original search at `place`, exactly: its rings step by two working pixels, so on fine detail a
        start that is one pixel off can miss a subject right beside it. seen: it is there, so search only near it."""
        size, shift = camera.working_size, []
        for axis, p in enumerate(place):
            at = camera.read(chase.RECTS + 32 + 4 * axis, 'i')          # left, top of the last match, working pixels
            shift.append(min(max(int(np.floor(p * size[0] / chase.W + .5)) - 8 - at, 2 - at), size[axis] - 20 - at))
        camera.shift, radius = shift, camera.radius
        most = min(radius, BESIDE if s.scanned else SEARCH)
        if seen:
            most = min(most, reach or int(s.allowance(camera) * size[0] / chase.W))
        s.radius = most
        camera.uc.mem_write(camera.params + 1, bytes([most]))
        deliver()
        camera.uc.mem_write(camera.params + 1, bytes([radius]))
        camera.shift = None

    def passes(s, camera, x, y):
        """May (x, y) be used? What has not once looked right for STALE ms is held to the limit for a lost subject: it is probably none."""
        stale = camera.now - s.good > STALE
        return s.looks.fits(s.image, x, y, (FOUND if s.lost or stale else LIMIT) - s.away(camera, x, y)) or not stale and s.out(camera, x, y)

    def taken(s, camera, r):
        jumped = s.away(camera, r.x, r.y) > 0
        ms, place = camera.now - s.matched, np.array([r.x, r.y], float)
        step = place - s.place - s.movement.total
        s.matched, s.place = camera.now, place
        s.movement.matched()
        first, now = (l.difference(s.image, r.x, r.y) for l in (s.looks.first, s.looks.recent))
        s.jumped = (s.jumped or jumped or s.shaken) and first > CLEAR
        s.shaken = False
        if 'speed' in s.parts and ms < 100 and not s.jumped and not s.lost and first <= LIMIT and s.pace < FAST:
            s.speed = s.speed + (step / max(ms, 1) - s.speed) / SLOW
        s.here = first
        usual = 'look' not in s.parts or now <= max(ALIKE, 2 * s.usual(0))
        if first <= FOUND and not s.jumped:             # after a jump the subject is looked for elsewhere until a match is CLEAR
            s.good = camera.now
            s.alike = [v for v in s.alike if camera.now - v[0] < USUAL] + [(camera.now, now)]
        s.sure_of_it = bool(usual and first <= LIMIT and not s.jumped and camera.now - s.good <= DOUBT)     # after that the renewed look may have learnt the background
        if not s.jumped and first <= LIMIT:
            s.looks.accept(s.image, r.x, r.y, s.level(), camera.now - s.pressed < SHARPEN, ms)
        for v in s.unread:
            s.vote.accept(*v)
        s.unread = [(camera.now, s.distance(camera, r.x, r.y))]
        s.sized(r)
        if s.sure_of_it and first <= CLEAR and not s.scanned and s.radius < LITTLE and camera.now - s.watched >= WATCH:
            s.watch(camera, r.x, r.y)

    def usual(s, unknown):
        """The usual difference of the last good matches."""
        return np.median([d for _, d in s.alike]) if s.alike else unknown

    def sized(s, r):
        """Take the looks again, at the size the subject has now, when it came closer or went away. Only what moves gradually
        does; after a leap the readings see something else, and the size is what it was."""
        if not {'look', 'distance'} <= set(s.parts) or not s.vote.seen or s.jumped:
            return
        now = float(np.median([d for _, d in s.vote.seen[-3:]]))
        if s.looks.distance is None or s.vote.leapt or s.matched - s.pressed < SHARPEN:      # early readings are not sure yet
            s.vote.leapt = False
            s.looks.distance = now
        elif abs(now - s.looks.distance) > max(CLOSER * abs(s.looks.distance), 3 * s.vote.depth) and s.sure_of_it:
            s.looks = Looks(Look.of(s.image, r.x, r.y, s.band, s.inner()))
            s.looks.level = s.looks.base = s.level()
            s.looks.distance = now

class GuardedCamera(session.Camera):
    """Asks the prototype before the original uses what its search found (SEARCHED). A refusal is written as "nothing accepted",
    so the original itself restores the old template and position and counts a loss. With the part 'restart' the frame task is not told that the follower gave up (result code 4), so it does not
    start it again on the reported point; the follower goes on searching."""
    def __init__(s, *a, **kw):
        super().__init__(*a, **kw)
        s.uc.hook_add(UC_HOOK_CODE, s._searched, begin=SEARCHED, end=SEARCHED)

    def _searched(s, uc, addr, size, _):
        score = s.read(chase.STATE + 0x20, 'I')
        if s.asked is None:
            return
        step = chase.W // s.working_size[0]
        ok = False
        if score < chase.NO_SCORE:
            x, y = (step * (s.read(chase.RECTS + 32 + k, 'i') + 8) for k in (0, 4))
            ok = s.asked(s, x, y, score)
        if ok is False:
            ok = s.prototype.takes(s)
            if ok is not False:
                s.write(chase.STATE + 0x20, 'I', TAKEN)
        if ok is False:
            s.write(chase.STATE + 0x20, 'I', chase.NO_SCORE)
        elif ok is not True:                    # use this place instead: the original takes the new template there
            for k, v, limit in zip((0, 4), ok, s.working_size):
                s.write(chase.RECTS + 32 + k, 'i', min(max(int(round(v / step)) - 8, 2), limit - 18))

    def _to_follower(s, msg, payload):
        if msg == 0x174a and payload[0] == 1 and not s.following and s.start_there:
            place = s.prototype.wide(s) or tuple(s.prototype.expected(s))      # exactly instead of the focus point's centre
            payload, s.start_there = payload[:0x48] + struct.pack('<II', *(int(v) for v in place)) + payload[0x50:], False
        super()._to_follower(msg, payload)

    def new_start(s, point):
        """0x1658, which the firmware sends itself after a scan that moved the focus, with the user's old point (0x175eb5c,
        0x1789c10; nothing else sends it). The first look stays and the follower starts again where the subject is now.
        While it is lost nothing is gained by starting: the search goes on."""
        if not s.prototype or not {'look', 'restart'} & set(s.prototype.parts) or not s.prototype.looks:
            return super().new_start(point)
        if s.prototype.missed or not s.following:
            return
        s.start_there = True
        super().new_start(s.focus_point)
        s.chosen_start = False

    def press(s, point):
        s.start_there = False
        super().press(point)

    start_there = False         # the follower has to be started again, where the subject is now
    asked = None                # Guard.accepts during the search of a following frame

    def _to_frame_task(s, handler, msg, payload):
        if handler == session.RESULT and s.prototype and 'restart' in s.prototype.parts:
            if payload[1] in (4, 5):                    # 5: no match on this frame, 4: given up
                payload = payload[:1] + b'\5' + payload[2:]
        super()._to_frame_task(handler, msg, payload)

def camera(point, parts, **kw):
    if set(parts) - set(PARTS):
        raise ValueError(f'unknown part in {parts}; parts are {", ".join(PARTS)}')
    follower = set(parts) - {'wait'}
    return GuardedCamera(point, prototype=Guard(tuple(parts)) if follower else None, **kw)

class Wait:
    """Focus point choice: which points may be used. The follower's point if its reading fits the subject's distance so far, else the
    points within 1 of it that fit, else none (the focus stays). Fits: within NEAR depths of field, more by the subject's own speed; that
    does not grow with time, or a background fits in the end. The depth of field is the record's own (+0x30): it goes with the lens and
    its aperture. Everything counts by time and by a least number of readings, so it is the same at 7 and at 97 records a second.

    Only the follower's point tells the subject's distance. Neighbours may see something beside a narrow subject: learnt from, they led
    the distance away step by step until the subject itself did not fit any more. They teach only after SILENT ms
    without a reading there, and only what fits.

    A distance that does not fit is believed when enough of the time spoke for it, FARTHER ms or CLOSER ms if it is nearer (the point's
    edge only ever sees something farther away). A reading that fits ends a farther one, and takes back half of its time from a nearer
    one. While the follower is not sure a farther one counts an eighth: so no refusal of the follower's own point lasts.
    The same eighth lets the points beside it speak when its own is silent, but not while the follower is sure: then the subject looks
    as sharp as at the press, and what is measured beside it is something else.
    Going away is the dangerous direction: the edge of a point sees what is behind the subject all the time. So a farther reading is right at once only when it is the follower's own point's,
    and when the subject has become smaller by a ninth since its distance was read, and the reading is no farther than that says (as_small()); the lens is sent only to what was read (goes()).
    The size is late: from very near it becomes blurred before it has become smaller by a ninth. But then the readings go away step by step (allowed(), leaves()): three in a row, each
    farther than the one before by a depth of field and by no more than a quarter of the way to infinity, and no point beside it that still reads where that began. Something behind a subject
    at rest comes as one leap, or up and down. These are right at once, also of the points beside it if they agreed with its own when that was read last, and the lens is sent there.
    When it has grown by an eighth since the press, a reading of its own point that is much farther than it can be then (short()) counts an eighth too, and else as
    no reading: a point on the subject's edge sees half of the background.
    lost, sure_of_it: set by the caller for every record: the follower has no match, and its match looks like the subject as
    usual. Lost: the focus stays, whatever is measured.
    In the first SETTLE ms every reading of the follower's point counts, and the subject's distance is their median: one
    reading may have seen past the subject, or a leaf in front of it.

    What the original does with a refusal: as with a point that could not be measured. After about 2 s of that it would give up phase
    detection and move the lens through its range (record +0x158c = 0). holds() says when that must not happen: it is this rule that
    left out readings, not the measurement that failed. If nothing at all can be measured the original goes on as always; also if the subject's distance is not known
    and only points farther than one from the follower's can be measured, else nothing would ever find it again (ultratrack/docs/study/going-nearer.md).

    In a burst (records of kind 2, after a half press of the same press) the rule goes on, but only ever prefers: where it would allow
    nothing, the original has all its points. Refused there, a subject lost for 2 s would send the camera into a contrast scan
    between two pictures, which the original does not do while the background can be measured (docs/port.md).

    At the sides, outside of the columns PHASE, the camera has no phase detection. The original allows it only while the window's centre
    is inside, and else runs the lens through its whole range by contrast, however well the subject is seen.
    `goal` is the subject's own distance: the last reading of the follower's point that this rule used while the follower was sure. Not the
    original's result: that is filtered and predicted, and for some records after a leap in distance it is far from both. The last one, not a median:
    that would lag behind a subject that moves. Points beside it never move the goal; when they lead the focus away from it in the middle, it is not
    known any more, and at the side the goal holds against them.
    While it is known the window's centre stays inside, and that nothing can be measured out there is no reason for a scan either. The focus stays
    at the goal, and if the lens is elsewhere (it was on its way there; or the original measured something else when the subject was
    lost in a burst, or for a request that never asks this rule) it is sent back there. The same in a burst.
    That is "in focus" when the lens is there and the follower was sure within HELD ms. So nothing has to be remembered about what the original did
    in between. "There" is within NEAR depths of field; or the lens stands still for REST ms with the goal as its target, not farther than ASIDE: its place in
    the record can have an offset. It ends, and the original may scan, when the follower was not sure for twice as long as HELD, or when the lens
    was not there for HELD ms, also with records in between in which the subject was not at the side.

    While pictures are taken the follower gets none and tells nothing. How long it has not been sure is counted in its own time (`clock`), in which a silence is
    GAP long at most: so the hold outlasts a burst or a long exposure, and afterwards the follower has the rest of its 2 s to see the subject again. A follower that has
    not told anything for GONE ms counts as stopped, but not with the subject held at the side: there only after 2 * HELD ms of requests at half press
    (`quiet`), of which one counts LONGEST at most and those of a burst nothing."""
    PHASE = 3, 9                # first and last column
    NEAR = 3                    # depths of field
    CLOSER, FARTHER = 100, 160  # ms: 4 and 6 readings in a row at 30 per second
    LEAST = 2, 4                # readings, for the same two
    SETTLE, SOME = 200, 3       # ms and readings at the start; with fewer readings up to three times as long
    SILENT = 200                # ms without a reading of the follower's point after which the points beside it tell the distance
    NONE = 100                  # ms after a press without any reading within 1 point of the follower's after which 2 points away will do
    AHEAD = 300                 # ms for which the subject's own speed is carried on
    LONGEST = 200               # ms that one record can count
    HELD = 1000                 # ms for which a refusal keeps the original from its scan
    REST, ASIDE = 500, 10       # ms and depths of field
    GREW, BEFORE = 8, 1000      # by an eighth against the mean of so many ms: it has come nearer
    STEPS, AWAY, LEAVES = 3, 12, 500    # readings, each farther than the one before; depths, all three times one, of four two times; ms for which the lens goes after them
    GONE, GAP = 1000, 250     # ms without a result of the follower: it has stopped; and the most that such a time counts for the follower

    def __init__(s):
        s.heard, s.clock, s.follows = None, 0, True     # the follower's last result: its time, and in the follower's own time; it tells one with each record
        s.last_time, s.record, s.quiet = 0, None, 0          # of the last record that was ours: its time, the follower's clock; ms of requests at half press since the last result
        s.lost, s.sure_of_it, s.vote = False, True, Vote()
        s.vote.MEMORY, s.vote.ENOUGH = float('inf'), 2
        s.odd, s.spoken, s.nearer = [], 0, False        # (time, distance) that do not fit, the ms that speak for them, on which side
        s.since = s.own = s.asked = None                # times: of the last reading used, of the follower's point, of the last record
        s.start = None                                  # time of the first record
        s.base = 0, 4096                                # the subject's distance at the press, and its size then; or a reading that was believed against the size
        s.recent, s.steps, s.top = 0, 0, 0              # the last reading; so many in a row went farther, step by step; where they began
        s.leaving = -float('inf')                       # time of the last record in which it went away so
        s.going = False                                 # the lens goes after a subject that goes away
        s.known = s.beside = -float('inf')              # times: of the last record with a sure follower (by its clock), of the last one held at the side
        s.refused = -float('inf')                       # time of the last record in which something was measured, and nothing allowed, or that was held at the side
        s.goal = s.steer = s.off = None                 # the subject's distance; where the lens shall go now; since when it is not at the goal
        s.rest, s.still = float('inf'), None            # then: where it is, and since when it stands there with the goal as its target
        s.real = s.read = False                         # this record's choice is from readings at the subject; the goal was read in it
        s.says = None                                   # is it in focus? None: as the original says
        s.grown = False                                 # in this record the goal was moved by the size, at the side
        s.between = False                               # the present request is one between the pictures of a quick burst (kind 9); its record has mode 0
        s.size = s.usual = s.goal_size = 4096          # of the subject in the picture against the press (ultratrack/sim/rebuild/grown.py), told by the follower; its mean lately; what it was when `goal` was read
        s.mine, s.pick = False, None                    # the last record was one of these, or of another request at which something was held; the distance that takes the place of the sensor stage's own pick

    def tell(s, time):
        """The follower's result for the frame of this time."""
        s.clock += min(time - s.heard, s.GAP) if s.heard is not None else 0
        s.heard = time

    def gone(s, time, follower):
        """The follower has stopped: nothing of this is for it."""
        if s.follows:
            s.tell(time)
        return abs(s.heard - time) > s.GONE and not (follower is not None and s.quiet <= 2 * s.HELD and s.at_side(follower, False))

    def __call__(s, choice, time, center, points, follower):
        mode, s.real, s.read = getattr(choice, 'mode', pc.MODE), False, False
        burst = mode == pc.BURST
        if mode not in (pc.MODE, pc.BURST) or burst and s.since is None:        # a request of another kind; no reading at half press: nothing is known about the subject
            return None
        if s.gone(time, follower):
            return None
        window = [p for p in choice.window_points(center) if points[p][0] < 2]
        s.depth = choice.depth
        allowed = s.allowed(choice, time, window, points, follower)
        s.real = bool(allowed) and all(max(abs(p[0] - follower[0]), abs(p[1] - follower[1])) <= 1 for p in allowed)
        s.read = s.leaving == time or follower in allowed and (s.sure_of_it or s.leaves(time))
        if s.read:
            s.goal, s.goal_size = s.recent if s.leaving == time else points[follower][1], s.size
        elif s.real and s.goal is not None and (follower in allowed or not s.outside(follower)):
            now = points[follower][1] if follower in allowed else np.median([d for _, d in s.vote.seen[-3:]])
            if abs(now - s.goal) > s.NEAR * s.depth:
                if not s.as_large(now) and not s.as_small(now):
                    s.goal = None                                       # the focus goes somewhere else, and nobody is sure that this is the subject
                elif s.sure_of_it and s.GREW * (s.size - s.usual) <= s.usual and s.confirms(s.vote.seen[-1][1]):
                    s.goal, s.goal_size = int(s.vote.seen[-1][1]), s.size         # it stands again, and its distance is known: nothing much nearer is right from here on
        if burst:
            return allowed if allowed or s.at_side(follower, s.sure_of_it) else None
        if window and not allowed and s.since is not None and not s.outside(follower) and (s.goal is not None or any(max(abs(p[0] - follower[0]), abs(p[1] - follower[1])) <= 1 for p in window)):
            s.refused = time
        return allowed

    INFINITY = 0                # the lens's place for it

    def grew(s):
        """Lately, or since its distance was read."""
        return s.goal is not None and s.GREW * (s.size - min(s.usual, s.goal_size)) > min(s.usual, s.goal_size)

    def by_size(s):
        """Where the subject is if the size tells the distance since it was last read: as far from infinity as it is large."""
        return min(s.INFINITY + max(s.goal - s.INFINITY, 0) * s.size // s.goal_size, 32767)

    def as_large(s, distance):
        """It has come nearer, and that is no nearer than it has become larger, about."""
        return s.grew() and distance <= s.by_size() + (s.by_size() - s.goal) // 4 + s.NEAR * s.depth

    def shrank(s):
        """Since its distance was read."""
        return s.goal is not None and (s.GREW + 1) * s.size < s.GREW * s.goal_size

    def no_farther(s, distance, at):
        """Than the size says, about: it lags a little behind."""
        return distance >= at - max((at - s.INFINITY) // 8, s.NEAR * s.depth)

    def as_small(s, distance):
        """It has gone away, and that is no farther than it has become smaller, about."""
        return s.shrank() and s.no_farther(distance, s.by_size())

    def leaves(s, time):
        """Its readings went away step by step until a moment ago."""
        return time - s.leaving <= s.LEAVES

    def goes(s):
        """It has become smaller lately, and what its own point read is, or was once when the lens was sent there since then, no farther than it is smaller than at the press, about."""
        first, size = s.base
        lately = (s.GREW + 1) * s.size < s.GREW * s.usual
        s.going = s.going and lately
        return s.leaves(s.asked) or s.going or lately and s.no_farther(s.goal, s.INFINITY + max(first - s.INFINITY, 0) * s.size // size)

    def confirms(s, distance):
        """It has come about as much nearer as it has become larger."""
        return distance > s.goal and distance >= s.by_size() - (s.by_size() - s.goal) // 4

    def window(s, center, mode=pc.MODE):
        """Where the window of the next record lies; center: by the original's rule."""
        if s.goal is None:
            return center
        return min(max(center[0], s.PHASE[0]), s.PHASE[1]), center[1]

    def outside(s, follower):
        """The follower sees the subject where nothing can be measured."""
        return not s.lost and not s.PHASE[0] <= follower[0] <= s.PHASE[1]

    def at_side(s, follower, sure):
        """There, and its distance is known, and the follower was sure not long ago: the focus is held."""
        return s.goal is not None and s.outside(follower) and (sure or s.clock - s.known <= 2 * s.HELD)

    def holds(s, time, follower=None, mode=pc.MODE, ok=False, output=0, lens=0, phase=True):
        """The original must not start its scan now. Asked after every record, also those in which nothing was measured and nothing chosen.
        Of the record: ok: it has a distance, so the camera says "in focus"; output: that distance; lens: where the lens was; phase: the original goes on with phase detection. Sets `steer` and `says`."""
        s.steer = s.says = s.pick = None
        s.grown = False
        by_subject, real, read, s.real, s.read = s.real, s.real and ok, s.read, False, False    # nothing is chosen when nothing at all was measured
        # In a quick burst the lens goes where the sensor stage's own pick says, which at the side can only be the background. Only right after a record of ours: a request in
        # single AF is none, and what is measured in the middle in the burst may be the subject somewhere else. Everything else of it is as in a burst.
        gone = s.gone(time, follower)
        between = mode == 0 and s.between and s.mine and follower is not None and s.at_side(follower, s.sure_of_it)
        s.mine = not gone and (between or mode in (pc.MODE, pc.BURST))
        if not s.mine:
            if mode in (pc.MODE, pc.BURST):
                s.goal = None
            else:
                s.rest = float('inf')                                   # it moves the lens
            return False
        s.quiet = 0 if s.clock != s.record or mode != pc.MODE else s.quiet + min(time - s.last_time, s.LONGEST)
        s.last_time, s.record = time, s.clock
        if follower is not None and s.since is not None:
            if s.sure_of_it and not s.lost:
                s.known = s.clock
            if s.goal is not None:
                side = s.at_side(follower, s.sure_of_it)
                if side and time - s.beside > s.HELD and s.grew():
                    s.goal, s.goal_size, s.grown = s.by_size(), s.size, True        # it has grown since it was read, and out here nothing will be
                away = abs(lens - s.goal)
                there = away <= s.NEAR * s.depth
                real = real and abs(output - s.goal) <= s.NEAR * s.depth
                if there or real or read:
                    s.off = None
                elif side or s.off is not None:
                    if s.off is None:
                        s.off, s.rest = time, float('inf')
                    if abs(lens - s.rest) > s.depth or not side and output != s.goal:
                        s.rest, s.still = lens, time
                    there = time - s.still >= s.REST and away <= s.ASIDE * s.depth
                    if there:
                        s.off = time
                    elif side and time - s.off > s.HELD:
                        s.goal, side = None, False
                if not side and mode == pc.MODE and s.sure_of_it and not s.lost and s.grew():
                    target = int(np.median([d for _, d in s.vote.seen[-3:]])) if by_subject and not read else s.by_size()
                    if target - output > s.NEAR * s.depth:
                        s.steer = target                                # it comes nearer: the original takes that for an outlier, or nothing can be read so far out of focus
                if s.goes() and not side and mode == pc.MODE and (s.sure_of_it or s.leaves(time)) and not s.lost and (read or not by_subject) and output - s.goal > s.NEAR * s.depth:
                    s.steer, s.going = s.goal, True                     # the same when it goes away, but only to what its own point has read; also if nothing can be read while the lens is on its way there
                if side:
                    s.refused = s.beside = time
                    if not real:
                        s.steer, s.says = s.goal, there and s.clock - s.known <= s.HELD
                        s.pick = s.goal if between else None
        held = time - (s.beside if mode != pc.MODE else s.refused) <= s.HELD
        if follower is not None and not phase and not held and not s.lost and not s.outside(follower):
            s.goal = None                                               # the scan finds the subject, or whatever is there
        return held

    def allowed(s, choice, time, window, points, follower):
        passed, s.asked = 0 if s.asked is None else min(time - s.asked, s.LONGEST), time
        s.usual += int((s.size - s.usual) * passed / s.BEFORE)
        if s.lost:
            s.forget()
            return set()
        s.vote.depth = depth = choice.depth
        s.start = time if s.start is None else s.start
        away = lambda p: max(abs(p[0] - follower[0]), abs(p[1] - follower[1]))
        near = [p for p in window if away(p) <= 1]
        own = points[follower][1] if follower in near else None
        if s.since is None or s.own is None and own is not None:        # a new press, or the first reading of the follower's own point
            if s.since is None and not near and time - s.start >= s.NONE:
                near = window
            if not near:
                return set()
            first = follower if own is not None else min(near, key=lambda p: (away(p), -points[p][1]))
            s.pressed, s.early = time, [points[first][1]]
            s.recent, s.steps, s.top = s.early[0], 0, s.early[0]
            s.forget()
            s.vote.seen = []
            s.own = time if own is not None else None
            s.base = s.early[0], s.size
            return s.use(time, s.early[0], first)
        if own is not None and s.short(own) and not all(s.short(points[p][1]) for p in near):        # and a point beside it reads what can be
            if s.speaks(time, own, False, passed / 8):
                s.base = own, s.size
                return s.use(time, own, follower)
            near.remove(follower)
            own = None
        if own is not None:
            passed = min(time - s.own, s.LONGEST)               # the records between without a reading count for this one
            s.own = time
        going = s.steps >= s.STEPS
        if own is not None or near and going:                   # only its own point can begin it: beside something at rest a wall may slope away
            best = follower if own is not None else max(near, key=lambda p: points[p][1])
            d, most = points[best][1], max(points[p][1] for p in near)
            if (s.sure_of_it or going) and depth <= s.recent - d <= (s.recent - s.INFINITY) // (2 if going else 4) and most <= (s.top - s.steps * depth if s.steps else s.recent):
                s.steps += 1
            else:
                s.steps, s.top = 0, d
            s.recent = d
            if s.steps >= s.STEPS and (s.steps - 2) * (s.top - d) >= s.AWAY * depth:
                s.leaving = time
                s.forget()
                return s.use(time, d, best)
        if own is not None and s.sure_of_it and (time - s.pressed < s.SETTLE or len(s.early) < s.SOME and time - s.pressed < 3 * s.SETTLE):
            s.early.append(own)
            s.vote.seen = []
            s.use(time, np.median(s.early), follower)
            s.base = int(np.median(s.early)), s.size
            return {follower} if abs(own - s.vote.seen[0][1]) <= s.NEAR * depth else set()
        x, slack = s.vote.expected(min(time, s.since + s.AHEAD))
        gate = (s.NEAR - 1 + min(slack, 4)) * depth
        here = np.median([d for _, d in s.vote.seen[-3:]])
        off = lambda p: points[p][1] - x
        if s.grew() or s.shrank() or s.leaves(time):  # it may have stopped any time since: anywhere between the recent distance and the expected one is right
            off = lambda p: 0 if min(here, x) <= points[p][1] <= max(here, x) else min(points[p][1] - x, points[p][1] - here, key=abs)
        fits = {p for p in near if abs(off(p)) <= gate + 1e-6}                      # the camera code counts in whole numbers
        if s.grew():                                    # nearer, and as much larger
            fits |= {p for p in ([follower] if own is not None else near) if here < points[p][1] and s.as_large(points[p][1])}
        if own is not None and own < here and s.as_small(own):      # farther, and as much smaller; only its own point: those beside it see what is behind something small
            if follower not in fits:
                s.vote.seen = []                                    # from here on it is there, not on its way between the two
            fits |= {follower}
        if own is not None:
            if follower in fits:
                s.spoken -= passed / 2
                if not s.nearer or s.spoken <= 0:
                    s.forget()
                return s.use(time, own, follower)
            if own > x and s.goal is not None and s.GREW * (s.size - s.goal_size) > s.goal_size:
                passed *= 2                                     # it has grown since its distance was read last, so a nearer one is no surprise
            if s.speaks(time, own, own > x, passed if s.sure_of_it or own > x else passed / 8):
                return s.use(time, own, follower)
        elif near and (s.own is None or time - s.own > s.SILENT):
            best = min([p for p in near if p in fits] or near, key=lambda p: abs(points[p][1] - x))
            d = points[best][1]
            if fits:
                s.forget()
                s.use(time, d, best)
            elif not s.sure_of_it and s.speaks(time, d, d > x, passed / 8):
                return s.use(time, d, best)
        return fits

    def short(s, distance):
        """It has grown since the press, and this is much farther than it can be then: the point is on its edge, and reads something of what is behind it.
        A quarter: an error in the first distance and in the size comes with it, and a right reading must not be doubted."""
        first, size = s.base
        return s.GREW * (s.size - size) > size and 8 * size * (distance - s.INFINITY) < 6 * max(first - s.INFINITY, 0) * s.size

    def forget(s):
        s.odd, s.spoken = [], 0

    def speaks(s, time, distance, nearer, ms):
        """One more reading for another distance. True: from here on it is the subject's."""
        if nearer != s.nearer:
            s.forget()
        s.nearer, s.odd, s.spoken = nearer, s.odd[-7:] + [(time, float(distance))], s.spoken + ms
        if s.spoken < (s.CLOSER if nearer else s.FARTHER) or len(s.odd) < s.LEAST[not nearer]:
            return False
        s.vote.seen = s.odd[:-1]
        s.forget()
        return True

    def use(s, time, distance, point):
        s.since = time
        s.vote.add(time, float(distance))
        return {point}
