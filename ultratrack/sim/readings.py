"""What the focus measurement of each AF point would say, from a picture and its depth. One model for every design (guard, rebuild).

    r = Readings(times, pictures, positions, setting='likely', seed=0, lens=2000, motion=None)
    r(t) -> {point: (quality, position)}       quality 0 valid, 2 none; larger position = nearer, in units of 0.43 um at the sensor

pictures: per time a 480x640 uint8 brightness (Y) or its YCbCr picture, WITHOUT noise (the model adds the sensor's own).
positions: per time a 480x640 array of focus positions (`from_metres`, `from_surfaces`); 0 is infinity. Either may be a list or a
function of the index. lens: where the lens stands while measuring; use the subject's distance at the start, for which the pictures are
sharp. motion(t): (x, y) pixels per ms the picture moves, for a longer exposure than the pictures have.
t must be one of `times`. The same t always gives the same answer, so every version of a design sees the same readings.

How: phase detection as a calculation, not as a guess per point. Of each pixel the two half pupils see the picture shifted against
each other in proportion to its defocus. Per point and strip the rows are added up to one line for each half; the shift that makes the
two lines agree best is one part reading. So neighbouring records are alike while the camera is still, a mixed area gives the stronger
contrast's distance or one in between, and a plain area nothing: all of this follows, none is put in.

FROM THE FIRMWARE (4.41): area = 7 % of the picture width, a full step between points; 4 sub-areas, one line of
samples each; 3 results of each; the contrast test and the rule that makes one reading of the 12 parts, with their factory limits.
GEOMETRY: shift = 0.424 x defocus / f-number for two half discs. ASSUMED: sub-areas are strips on top of each other; the three results are
two sets of rows and both together; everything in `Setting`; the limit on how badly the two lines may agree.
"""
import dataclasses, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import point_choice as pc

W, H = 640, 480
AREA = 45                                       # px: 7 % of the width [firmware 0x5d41]
STRIPS, SETS = 4, 3
SHIFTS = 6                                      # px each way that are compared; the pictures' pixel is 1.5 samples of the camera's line
F_NUMBER, SENSOR = 2.8, 23.5                    # as the pictures were rendered; mm wide
PER_UNIT = .424 * pc.UNIT / 100 / F_NUMBER / (1000 * SENSOR / W)      # px of shift per position unit

CIRCLE = pc.DEPTH / 430                         # position units per 0.01 um of blur circle at f/2: 0x5800 = 430 is one DEPTH
GAP, NEAR, NEEDED = (round(k * CIRCLE) for k in (160, 100, 1000))      # 0x11331, 0x11330, 0x11322; whole units, as in the camera
TESTED = 2600 * CIRCLE                          # 0x1132f: contrast is only tested this near the focus
STEP, CONTRAST = 15, 15                         # 0x1132e: smaller steps don't count; 0x1132a: least contrast
ENOUGH, CLEARLY = 5, 4                          # parts in a group 0x1133e; more than the nearer group 0x11333
NEAR_ENOUGH, SLOPE, SIDE = 4, 4, 6              # 0x11336, 0x11337, 0x11338 and 0x11339

@dataclasses.dataclass(frozen=True)
class Setting:
    """All ASSUMED; the firmware does not tell them."""
    counts: float       # of the sensor's scale for full white; sets what the firmware's contrast limits mean
    light: float        # electrons in one sample of a line at full white: noise
    delay: float        # ms from the exposure to the use of its reading
    exposure: float     # ms of blur by movement, on top of what the picture has
    failing: float      # share of the points that fail for no visible reason, 5 records at a time
    agree: float = .5   # the two lines may differ by this share of their contrast

SETTINGS = {'easy':   Setting(16384, 50000, 0, 0, 0.),
            'likely': Setting(4096, 10000, 33, 4, .05),
            'hard':   Setting(1024, 2000, 67, 12, .2)}

def from_metres(metres, focal=35):
    """Depth map in metres (inf or nan: nothing there) -> focus positions."""
    with np.errstate(divide='ignore', invalid='ignore'):
        p = focal ** 2 / np.asarray(metres, np.float32) * 100 / pc.UNIT
    return np.minimum(np.nan_to_num(p, nan=0., posinf=32767), 32767)

def from_surfaces(surfaces, back):
    """[(x, y, width, height, position)] in pixels, nearest first -> focus positions."""
    out = np.full((H, W), back, np.float32)
    for x, y, w, h, d in reversed(surfaces):
        a, b, u, v = (max(int(np.ceil(k)), 0) for k in (x - w / 2, x + w / 2, y - h / 2, y + h / 2))
        out[u:v, a:b] = d
    return out

def combine(parts, valid, whole=None):
    """The firmware's rule (0x18a5b54, mode 8): 3 x 4 part readings (or 12, set by set), relative to the lens -> (value, why) or (None, why).
    The nearest group of at least ENOUGH parts without a gap of GAP; a farther one only if it has CLEARLY more. Without a group the
    mean without the two extremes, if enough parts are in focus, if they rise or fall evenly from strip to strip, or if they agree on
    the direction; else `whole`, the reading of the whole area."""
    parts, valid = np.reshape(parts, (SETS, STRIPS)).astype(float), np.reshape(valid, (SETS, STRIPS)).astype(bool)
    d, best = np.sort(parts[valid])[::-1], None
    if len(d) <= 1:
        return None, 'too few'
    middle = float(d[1:-1].mean() if len(d) > 2 else d.mean())
    for g in np.split(d, np.flatnonzero(-np.diff(d) >= GAP) + 1):
        if len(g) >= ENOUGH and (best is None or len(g) > len(best) + CLEARLY):
            best = g
    if best is not None:
        return (float(best.mean()) if len(best) < SETS * STRIPS else middle), 'group'
    front, behind, near = (d > 0).sum(), (d < 0).sum(), (np.trunc(abs(d)) < NEAR).sum()
    if near >= NEAR_ENOUGH:
        return middle, 'in focus'
    steps = np.diff(parts[:2], axis=1)[valid[:2, 1:] & valid[:2, :-1]]
    up, down = (steps > 0).sum(), (steps < 0).sum()
    if max(up, down) >= SLOPE and min(up, down) == 0:
        return middle, 'slope'
    if abs(round(middle)) <= NEEDED:
        return None, 'near, no agreement'
    few, many = sorted((front, behind))
    if few == 0 and many >= SIDE:
        return middle, 'one side'
    if few and many > few + 3 and many + near >= max(SIDE, (6 - few) * few):
        return middle, 'mostly one side'
    return (whole, 'whole area') if whole is not None else (None, 'no agreement')

X0, Y0 = np.array([np.subtract(pc.point_xy(p), AREA // 2) for p in pc.POINTS]).T       # the areas' corners
EDGES = np.linspace(0, AREA, STRIPS + 1).astype(int)

class Readings:
    def __init__(s, times, pictures, positions, setting='likely', seed=0, lens=2000, motion=None):
        s.times, s.setting = list(times), SETTINGS[setting] if isinstance(setting, str) else setting
        s.pictures, s.positions, s.seed, s.lens, s.motion, s.cache = pictures, positions, seed, lens, motion, {}

    def _get(s, what, i):
        return what(i) if callable(what) else what[i]

    def seen(s, t):
        """Index of the exposure whose reading is there at time t."""
        return max(np.searchsorted(s.times, t - s.setting.delay + 1, 'right') - 1, 0)

    def __call__(s, t):
        if t not in s.cache:
            s.cache[t] = s._read(t)
        return dict(s.cache[t])

    def light(s, i):
        """The picture in linear light, 0-1, blurred by the longer exposure."""
        a = np.asarray(s._get(s.pictures, i))
        a = ((a[..., 0] if a.ndim == 3 else a) / 255.).astype(np.float32) ** 2.2
        if s.motion and s.setting.exposure:
            v = np.multiply(s.motion(s.times[i]), s.setting.exposure)
            n = min(int(np.ceil(np.hypot(*v))), 24)
            if n > 1:
                a = sum(np.roll(a, tuple(int(round(k * c)) for c in v[::-1]), (0, 1)) for k in np.linspace(-.5, .5, n)) / n
        return a

    def halves(s, a, position):
        """The picture as the two halves of the lens see it."""
        shift, x = (position - s.lens) * PER_UNIT / 2, np.arange(W, dtype=np.float32)
        out, row = [], np.arange(H)[:, None] * W
        for sign in (1, -1):
            u = np.clip(x + sign * shift, 0, W - 1.001)
            j = u.astype(np.int32)
            k, f = row + j, u - j
            out.append(a.ravel()[k] * (1 - f) + a.ravel()[k + 1] * f)
        return out

    def parts(s, t):
        """(defocus in position units, valid) of every point: 91 x 3 results x 4 strips; and the whole area's defocus or nan."""
        c, i = s.setting, s.seen(t)
        lines, m = np.zeros((2, len(pc.POINTS), SETS, STRIPS, AREA + 2 * SHIFTS), np.float32), SHIFTS
        for k, a in enumerate(s.halves(s.light(i), s._get(s.positions, i))):
            a = np.pad(a, m + 1, 'edge')
            for e in range(STRIPS):
                rows, cols = Y0[:, None] + np.arange(EDGES[e], EDGES[e + 1]) + m + 1, X0[:, None] + np.arange(-m, AREA + m) + m + 1
                cut = a[np.clip(rows, 0, H + 2 * m + 1)[:, :, None], np.clip(cols, 0, W + 2 * m + 1)[:, None, :]]
                lines[k, :, 0, e], lines[k, :, 1, e], = cut[:, ::2].mean(1), cut[:, 1::2].mean(1)
        rng = np.random.default_rng((s.seed, 12, int(t * 10)))
        lines[:, :, :2] += rng.normal(0, 1, lines[:, :, :2].shape) * np.sqrt(np.maximum(lines[:, :, :2], 1e-4) / c.light)
        lines[:, :, 2] = lines[:, :, :2].mean(2)
        a, b = lines[0][..., m:-m], lines[1]
        cost = np.stack([((a - b[..., m + k:m + k + AREA]) ** 2).sum(-1) for k in range(-m, m + 1)], -1)
        k = cost.argmin(-1)
        g = np.take_along_axis(b, k[..., None] + np.arange(AREA), -1)          # the second half, moved to where it fits best
        slope, rest = np.gradient((a + g) / 2, axis=-1), a - g
        power = (slope ** 2).sum(-1) + 1e-12
        fine = np.clip((rest * slope).sum(-1) / power, -1, 1)
        spread = ((a - a.mean(-1, keepdims=True)) ** 2).sum(-1) + 1e-12
        left = ((rest - fine[..., None] * slope) ** 2).sum(-1) / spread / 2
        defocus = (k - m + fine) / PER_UNIT
        # the firmware's contrast: the steps over STEP, per sample, against the root of darkest + brightest
        n = a * c.counts
        steps = abs(np.diff(n, axis=-1))
        contrast = 100 * np.where(steps > STEP, steps, 0).sum(-1) / AREA / np.sqrt(n.max(-1) + n.min(-1) + 1e-6)
        contrast, tested = contrast[:, :1], abs(defocus).min(1, keepdims=True) < TESTED     # one test per strip, for its three results
        valid = (left < c.agree) & (k > 0) & (k < 2 * m) & ~(tested & (contrast < CONTRAST))
        # the second result's strips taken together, if at least 3 are valid and on the same side of the focus
        weight, two = power[:, 1] * valid[:, 1], defocus[:, 1]
        whole = (weight * two).sum(-1) / (weight.sum(-1) + 1e-12)
        one_way = ((two > 0) | ~valid[:, 1]).all(-1) | ((two < 0) | ~valid[:, 1]).all(-1)
        return defocus, valid, np.where((valid[:, 1].sum(-1) >= 3) & one_way, whole, np.nan)

    def _read(s, t):
        defocus, valid, whole = s.parts(t)
        rng = np.random.default_rng((s.seed, 13))
        phase = rng.random(len(pc.POINTS))
        out = {}
        for j, p in enumerate(pc.POINTS):
            v, _ = combine(defocus[j], valid[j], None if np.isnan(whole[j]) else whole[j])
            spell = np.random.default_rng((s.seed, 14, j, int(t / 165 + phase[j])))      # 5 records of 33 ms
            out[p] = (2, 0) if v is None or spell.random() < s.setting.failing else (0, int(np.clip(round(v + s.lens), -32768, 32767)))
        return out
