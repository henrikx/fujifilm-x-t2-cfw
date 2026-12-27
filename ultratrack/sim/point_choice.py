"""The original choice of the focus point at half press in Wide/Tracking (AF-C, request kind 8), one record at a time.

Original ARM code: the whole tracker 0x18b8918 with its choice 0x18b14d4, and the box group builder 0x1768ebc.
Written in Python after the code: which group is drawn (0x176fa24, 0x176fbb8) and the point reported (0x17b0734).
Made up by the caller: every point's distance and whether it has a valid measurement, and the follower's point.
(Not called select.py: that name would hide the standard library's select module from everything run with ultratrack/sim/ on the path.)
"""
import struct, dataclasses
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as A
import tracker
from tracker import Tracker, HISTORY, RECSIZE, ADVANCE, DEPTH

COLS, ROWS, SIDE = 13, 7, 5
POINTS = [(c, r) for r in range(ROWS) for c in range(COLS)]
MODE, AREA_MODE = 6, 5                          # request kind 8 (0x1773184), Wide/Tracking
BETWEEN = 9    # kind of the request between the pictures of a quick burst; its record has mode 0
BURST = 2                                       # the mode of every record while the camera is in a burst: Choice.mode = BURST from there on
CHOOSE = 0x18b14d4
FLAGS, STEPS = 0x1b56748, 0x1b56810             # per candidate: what holds for it, and its distance step
WEIGHTS = 0x1b564e0
BUILD_GROUP, SETTING = 0x1768ebc, 0x5b8d
IN, OUT = tracker.STACK + 0x1000, tracker.STACK + 0x2000
SHOWN_AFTER = 0x4f6f                            # records the old boxes stay when there is no usable result

FOLLOWED, BURSTING = 0xd2e364, 0x118bb4c        # where the address of the follower's point is; the burst flag
KIND = 0x1773184        # what kind of record a request makes
REQUEST = {0xd25f1c: AREA_MODE, 0xd24aec: 0, 0xd24b7c: 0, 0x17bd0c8: 0, 0xd24f6c: 16 | 9 << 16}      # area mode, lens and shape of the picture, for 0x17be840 and 0x17aed68

# The tracker extrapolates in distances, not in focus positions, and converts back (0x18b1f74, 0x18b2958). Both need
# the lens's own table, so a thin lens stands in: a 35 mm f/2. ASSUMED: 1 position unit moves the image by
# 0.43 um, which makes one depth of field DEPTH (40) units at f/2 (the camera's 4.3 um circle, id 0x5800).
FOCAL, APERTURE, UNIT = 35, 6, 43               # mm; index in third stops from f/1; hundredths of a um
LENS, INFINITY = FOCAL * FOCAL * 10000 // UNIT, 10000
TO_DISTANCE, TO_POSITION = 0xd21ce0, 0xd21f48

# Lens data that isn't in the update (0 there), as the depth formula 0xd1e4a4 reads it, for a lens with one focal length
APERTURES, SCALE, SENSITIVITY, F_NUMBERS = 0x1a0f82, 0x1a2640, 0x1b1b00, 0x1b2400

def lens_data(e):
    for i in range(11):
        e.write(tracker.BLOB + SENSITIVITY + 2 * i, 'H', UNIT)
    e.write(tracker.BLOB + APERTURES, 'B', 31)
    e.write(tracker.BLOB + SCALE, 'H', 1000)
    for i in range(31):                         # 1000 x aperture value; 0xd1c268 makes the f-number of it
        e.write(tracker.BLOB + F_NUMBERS + 2 * i, 'H', round(1000 * i / 3))

def distance_cm(position, focal=FOCAL):
    lens = LENS * focal ** 2 / FOCAL ** 2
    position = (position & 0xffff ^ 0x8000) - 0x8000
    return INFINITY if position * INFINITY <= lens else max(1, round(lens / position))

def position_at(cm, focal=FOCAL):
    return min(round(LENS * focal ** 2 / FOCAL ** 2 / max(cm & 0xffff, 1)), 32767)

def window(p):
    """Centre of the 5x5 window around point p, at least two points from the edge (0x17be840)."""
    h = SIDE // 2
    return min(max(p[0], h), COLS - 1 - h), min(max(p[1], h), ROWS - 1 - h)

def point_xy(p):
    return int((70 * p[0] + 80) * 0.64 + 0.5), int((70 * p[1] + 165) * 0.64 + 0.5)

@dataclasses.dataclass
class Chosen:
    point: tuple        # what the AF task reports: the chosen point, or the window centre when there is none
    index: int          # +0x1576, 255 = none
    valid: bool         # the chosen point has a measurement
    boxes: tuple        # points drawn
    ok: int             # +0x1571
    state: int          # +0x153a: 0 accepted, 1/2 held as an outlier, 3 re-acquired
    reason: int         # +0x1570
    distance: int       # +0x1578, the distance used
    output: int         # +0x1572

class Choice(Tracker):
    ENTRY = tracker.TRACKER
    def __init__(s, cfg_overrides=None, prevention=None, focal=FOCAL, depth=DEPTH, **kw):
        """prevention(choice, time, center, points, follower) -> window points the choice may use, or None for all.
        Asked just before 0x18b14d4 runs, so it can use what an ARM patch there could use. If it has holds(...) (Wait in guard.py), that is asked after
        the tracker: True keeps the record's +0x158c at 1, so the AF task does not go over to a contrast scan; in a burst also +0x158b, so that it does not measure again.
        After that `steer` is where the lens shall go instead (+0x1572) or None, `says` whether the result is "in focus" or None for the original's own.
        If it has window(center, mode), that says where the window lies instead of the original's rule.
        depth: of field, in position units, as the record has it at +0x30."""
        super().__init__(cfg_overrides, mode=MODE, **kw)
        s.depth = depth
        s.focal, s.distance_cm = focal, lambda p: distance_cm(p, focal)
        s.e.stubs.update({TO_DISTANCE: (s.distance_cm, 'thin lens'), TO_POSITION: (lambda cm: position_at(cm, focal), 'thin lens')})
        s.e.stub(TO_POSITION)
        lens_data(s.e)
        s.prevention, s.last, s.boxes = prevention, None, ()
        s.of_frame = None                       # time of the frame the follower's result in a record is from; None: the record's own time
        s.args = s.last_args = None            # (time, window centre, points, follower), this and the previous record
        s.e.uc.hook_add(UC_HOOK_CODE, s._choosing, begin=CHOOSE, end=CHOOSE)

    def _choosing(s, uc, addr, size, _):
        s.choosing_with_previous = uc.reg_read(A.UC_ARM_REG_R1) != 0
        if s.prevention is None:
            return
        allowed = s.prevention(s, *s.args)
        if allowed is None:
            return
        for k, p in enumerate(s.window_points(s.args[1])):
            if p not in allowed:
                s.e.write(FLAGS + 4 * k, 'I', 0)
                s.e.write(s.record() + 0xc4 + k * 0x68, 'B', 2)

    @staticmethod
    def window_points(center):
        return [(center[0] + c, center[1] + r) for r in range(-2, 3) for c in range(-2, 3)]

    candidates = ()                             # what a scan by contrast says of each point: kind, 0 for none, and place

    def centre(s, follower):
        """Of the window, for the follower's point."""
        c = window(follower)
        if hasattr(s.prevention, 'asked_at'):
            s.prevention.asked_at(follower, c)
        return s.prevention.window(c, s.mode) if hasattr(s.prevention, 'window') else c

    def place(s, follower):
        """The follower's point as the original's code finds it when it makes a request."""
        for at, v in REQUEST.items():
            if at not in s.e.stubs:
                s.e.stubs[at] = v, ''
                s.e.stub(at)
        if KIND not in s.e.stubs:
            s.e.stubs[KIND] = (lambda _: s.mode), ''
            s.e.stub(KIND)
        s.e.write(s.e.read(FOLLOWED, 'I'), 'I', follower[0]), s.e.write(s.e.read(FOLLOWED, 'I') + 4, 'I', follower[1])
        s.e.write(BURSTING, 'B', s.mode == BURST)

    def step(s, time, points, follower, lost=False, lens=None, xy=None, peak=None):
        """points: {(col, row): (quality 0/1 valid or 2 not, position)}. follower: its point (the window follows it),
        xy: its exact position if it isn't the point's centre. lost: the follower's last result was not 'found'.
        With `mode` above 6 it is a record by contrast; peak: what its scan gives as the place of the best contrast."""
        e = s.e
        center = s.centre(follower)
        prev = s.record() if s.frame else None
        prev_out = e.read(prev + 0x1572, 'h') if s.frame else points[follower][1]
        if s.frame:
            e.call(ADVANCE)
        r = s.record()
        rec = bytearray(b'\xff' * RECSIZE)
        lens = prev_out if lens is None else lens
        c = center[1] * COLS + center[0]
        x, y = xy or point_xy(follower)
        def put(off, fmt, *v):
            struct.pack_into('<' + fmt, rec, off, *v)
        put(4, '12B', s.mode, 0, 0, 0, 0, AREA_MODE, SIDE * SIDE, 0, min(s.frame, 255), 0, 0xff, 0)
        put(0x10, 'HH', c, c)
        for off, v in ((0x1c, 0), (0x1e, 0), (0x20, APERTURE), (0x22, 0), (0x2a, 0), (0x30, s.depth),
                       (0x32, tracker.NEAR_LIMIT), (0x34, tracker.FAR_LIMIT), (0x3c, lens), (0x3e, s.distance_cm(lens)),
                       (0x40, 0), (0x48, 0), (0x4a, APERTURE), (0xbc, 0), (0xbe, lens), (0xc0, 0)):
            put(off, 'h', v)
        for off, v in ((0x24, 0), (0x2c, round(s.focal * 10)), (0x38, time), (0x44, 0), (0xac, time if s.of_frame is None else s.of_frame), (0xb8, time),
                       (0x1514, time)):
            put(off, 'I', v)
        for off in (0x28, 0x36, 0x37):
            put(off, 'B', 0)
        rec[0x4c:0xa7] = bytes(0x5b)
        put(0xa8, 'HH', x, y)
        put(0xb0, 'B', 1 if lost else 0)
        cand = s.window_points(center)
        for k in range(49):
            o = 0xc4 + k * 0x68
            rec[o:o + 0x68] = bytes(0x68)
            q, pos = points[cand[k]] if k < len(cand) else (2, 0)
            put(o, 'B', q)
            if q < 2:
                put(o + 2, 'hh', pos, s.distance_cm(pos))
                put(o + 0x40, '10i', *[10000] * 10)
        if s.mode > MODE:
            put(0xb8, 'I', 0)
            put(0x4b2, 'h', peak or 0)
            for k, (kind, place) in enumerate(s.candidates):
                put(0xdc + 20 * k, 'BBh', kind, 0, place)
        e.uc.mem_write(r, bytes(rec))
        s.last_args, s.args = s.args, (time, center, points, follower)
        s.choosing_with_previous = None
        e.call(s.ENTRY)
        if s.mode > MODE and hasattr(s.prevention, 'by_contrast'):
            s.prevention.by_contrast(time, follower, lens)
            if s.prevention.steer is not None:
                e.write(r + 0x1572, 'h', s.prevention.steer)
        elif hasattr(s.prevention, 'holds'):
            if s.prevention.holds(time, follower, s.mode, s.ok, e.read(r + 0x1572, 'h'), lens, s.uses_phase):
                e.write(r + 0x158c, 'B', 1)
                if s.mode != MODE:
                    e.write(r + 0x158b, 'B', 1)
            if s.prevention.steer is not None:
                e.write(r + 0x1572, 'h', s.prevention.steer)
        s.frame += 1
        g = lambda off, fmt: e.read(r + off, fmt)
        index, quality, ok, shown = g(0x1576, 'B'), g(0x1577, 'B'), g(0x1571, 'B'), g(0x1590, 'B')
        point = cand[index] if index < len(cand) else center        # 0x17b0734
        if ok == 1:
            s.boxes = s.group(center, index, points) if quality < 2 and index < len(cand) else ()
        elif shown != 1:                                            # otherwise the last group stays (0x176864c)
            s.boxes = ()
        s.last = Chosen(point, index, quality < 2 and index < len(cand), s.boxes, ok, g(0x153a, 'B'), g(0x1570, 'B'),
                        g(0x1578, 'h'), g(0x1572, 'h'))
        return s.last

    @property
    def ok(s):
        return s.e.read(s.record() + 0x1571, 'B') == 1

    @property
    def in_focus(s):
        """What the result of the last record says (0x176fa24): with AF-C priority FOCUS no picture is taken without it."""
        says = getattr(s.prevention, 'says', None)
        return s.ok if says is None else says

    @property
    def once(s):
        """Record +0x158b. When it is 0 in a burst the original measures again before the picture."""
        return s.e.read(s.record() + 0x158b, 'B') != 0

    @property
    def uses_phase(s):
        """Record +0x158c. When it is 0 the AF task (0x177081c) gives up phase detection for a contrast measurement."""
        return s.e.read(s.record() + 0x158c, 'B') == 1

    def group(s, center, index, points):
        """The drawn group, by the original 0x1768ebc, input as 0x176fbb8 fills it: up to 5 points at the chosen
        distance, within 1 point of the chosen one, that were also in the group in half of the last 300 or 500 ms
        (0x1766f50). ASSUMED: that last filter is on. It is off when the measurement's own 26th, combined area is
        valid and was its pick; here that area is always invalid."""
        cand, m = s.window_points(center), bytearray(0x100)
        put = lambda off, fmt, *v: struct.pack_into('<' + fmt, m, off, *v)
        slot = lambda k: k // SIDE * 7 + k % SIDE
        put(0, 'B', 5)
        put(0x38, 'II', SIDE, SIDE)
        put(0x40, 'hB', 0, APERTURE)                 # zoom position (one in a prime), aperture
        put(0x44, 'II', *center)
        put(0x4c, 'Bxh', slot(index), points[cand[index]][1])
        n = 0
        for k, p in enumerate(cand):
            if points[p][0] < 2:
                put(0x51 + n, 'B', slot(k))
                put(0x82 + 2 * n, 'h', points[p][1])
                n += 1
        put(0x50, 'B', n)
        s.e.uc.mem_write(IN, bytes(m))
        s.e.uc.mem_write(OUT, bytes(0x400))
        i = s.e.read(tracker.INDEX, 'H')
        s.e.write(tracker.INDEX, 'H', i + 1)            # the camera has moved to the next record by now (0x18ae154)
        s.e.call(BUILD_GROUP, IN, OUT)
        s.e.write(tracker.INDEX, 'H', i)
        n = s.e.read(OUT + 8, 'B')
        xy = struct.unpack(f'<{2 * n}I', s.e.uc.mem_read(OUT + 12, 8 * n))
        return tuple(sorted(zip(xy[::2], xy[1::2])))

    # --- why a point won ---------------------------------------------------------------------------
    def weights(s):
        w = list(s.e.uc.mem_read(WEIGHTS, 16))
        return {'distance': w[:6], 'near cluster': w[6], 'cluster 2': w[7], 'cluster 3': w[8], 'near centre': w[9],
                'row': w[10], 'used last': w[11], 'used last wide': w[12], 'near follower': w[13], 'follower': w[14],
                'nearest of group': w[15]}

    def scores(s):
        """{index: {part: points}} for the last record: 0x18b14d4 in Python, for area mode 5, from the flags it saw."""
        w, r, p = s.weights(), s.record(), s.record(1)
        dist, rd = list(w['distance']), lambda o, f: s.e.read(p + o, f)
        last, wide, near = w['used last'], w['used last wide'], w['near cluster']
        c2, c3 = w['cluster 2'], w['cluster 3']
        if s.choosing_with_previous and s.e.read(r + 0xc, 'B') >= 2:
            slow = abs(rd(0x1558, 'h')) <= s.e.cfg(0x5026) * rd(0x30, 'H') >> 2
            if rd(0x1529, 'B') == 0 or slow:
                dist = [d * s.e.cfg(0x5073 + i) >> 8 for i, d in enumerate(dist)]
                last, wide = last + (s.e.cfg(0x5079) >> 1), wide + (s.e.cfg(0x507a) >> 1)
            if rd(0x1529, 'B') - 1 in range(4):
                last = wide = 2
            if rd(0x1538, 'B') == 0:
                dist, c2, c3, near = [d >> 1 for d in dist], c2 >> 1, c3 >> 1, near >> 2
        steps = dist + [dist[4] >> 1, dist[5] >> 1]
        out = {}
        for k in range(SIDE * SIDE):
            f, d = s.e.read(FLAGS + 4 * k, 'I'), s.e.read(STEPS + 4 * k, 'I')
            if not f & 7:
                continue
            row, col = abs(k // SIDE - 2), abs(k % SIDE - 2)
            parts = {'valid': (110 if f & 1 else 100) + (100 if f & 2 else 0) + (5 if f & 4 else 0),
                     'near centre': (7 - row - col) * w['near centre'], 'row': -row * w['row'],
                     'distance': sum(v for i, v in enumerate(steps) if d >> i & 1)}
            for bit, name, v in ((0x10, 'cluster 2', c2), (0x20, 'cluster 3', c3), (0x100, 'near cluster', near),
                                 (0x200, 'nearest', near >> 1), (0x400, 'used last', last),
                                 (0x1000, 'used last wide', wide), (0x2000, 'near follower', w['near follower']),
                                 (0x4000, 'follower', w['follower']), (0x8000, 'nearest of group', w['nearest of group'])):
                if f & bit:
                    parts[name] = v
            out[k] = parts
        return out
