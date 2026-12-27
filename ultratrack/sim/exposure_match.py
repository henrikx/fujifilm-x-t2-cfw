"""The follower's references brought to the brightness of the picture: a prototype around the original search, like ultratrack/sim/variants.py.

The original compares each place with the subject as it was in the last match and at the start. It takes out the mean brightness of
a place but not its contrast, so when live view exposure changes the right place no longer fits. Here the change
of the whole picture's brightness is measured from one frame to the next, and just before a search both references, their mean
brightness and colour, and the limits for the score are multiplied by the change since they were taken. The picture is not touched.

Only the whole picture decides the factor, never the subject: another subject in its place stays as different as it was.
The limits go along, so in a darker picture, where all differences are smaller, a wrong place is not accepted more easily;
in a brighter one they go by the square, which leaves room for what one factor for all tones does not fit.

That factor is right for the middle tones only: near white a subject's contrast does not grow, and scaled references then fit a
wrong place better. So the references stay as they are until the original refuses; every refusal changes over to the other way.

`rows` (class Rows), without all that, is the part to keep: Matched takes other subjects more easily when it gets brighter.

Integers throughout: a factor is n / ONE.
"""
import struct
import numpy as np
from unicorn import UC_HOOK_CODE
import chase, session, variants

ONE = 1 << 16
STRIP = 20                                      # columns of the 160 wide picture
KEY = 40, 20                                    # the brightness is measured against one picture until it has moved this far, 160 wide
FIRST, LAST, LENGTH = 0x16c804, 0x17c804, 1024  # in the work buffer: 16x16 words, every second one in both directions used
FLAT = 256 * (8 * 256 + 1)                      # word of a pixel that is as bright as the mean, and so are its 8 neighbours
MEAN = chase.STATE + 4 * 0x2d                    # 256 - mean brightness of the last match
BLUE, RED, COLOUR = (chase.STATE + 4 * k for k in (0x9b, 0x9e, 0x99))   # of the first look, never renewed: mean Cb, Cr and (Cb - 128)^2 + (Cr - 128)^2
LIMITS = [chase.STATE + 4 * k for k in range(0xe, 0x2c)]        # for the scores: in use, and for each band of the last score
MORE_LIMITS = *range(0xa0, 0xd0, 4), *range(0xf4, 0x124, 4)     # in the parameters
NO_LIMIT = 6553500, 64 * 6553500, 10000000
SMALL = ONE // 50                               # a factor nearer to 1 than this changes nothing

def scaled(words, k):
    """A reference (words of 0 are not used) for a picture k / ONE times as bright. A word is (256 + p) * (2049 + sum of p over
    the neighbours), p: pixel minus mean; the product of the two p is small and grows as the rest here."""
    d = words.astype(np.int64) - FLAT
    return np.where(words == 0, 0, FLAT + (d * k // ONE)).astype('<i4')

class Matched(variants.Movement):
    """Movement, and the references at the brightness of the picture. level: brightness since the first frame;
    first, last: the level when the first look and the last match were taken."""
    def __init__(s):
        super().__init__()
        s.level = s.first = s.last_match = ONE
        s.camera, s.kept, s.key, s.before, s.moved = None, {}, None, None, (0, 0)
        s.on = False

    def estimate(s, a, b):
        """As Movement's, but the rows are compared only where both pictures show the same: after a jump of a third of the picture the
        rest shows other things, and with a change of brightness on top their sums no longer fit at all."""
        a, b = a.astype(np.int64), b.astype(np.int64)
        x = s._shift(a.mean(0), b.mean(0), s.LIMIT[0])
        n, d = a.shape[1] // STRIP, round(x / STRIP)
        a, b = (v.reshape(len(v), n, STRIP).sum(2) for v in (a, b))
        y = s._shift(a[:, max(0, -d):n - max(0, d)].mean(1), b[:, max(0, d):n - max(0, -d)].mean(1), s.LIMIT[1])
        s.moved = x, y
        return 4 * x, 4 * y

    @staticmethod
    def ratio(a, b, shift):
        """How much brighter b is than a in what both show, from the sums of their columns and rows. a, b: rows x columns."""
        a, b, k = a.astype(np.int64), b.astype(np.int64), ONE
        for axis, d in enumerate(shift):
            u, v = a.sum(axis), b.sum(axis)
            n = len(u)
            u, v = int(u[max(0, -d):n - max(0, d)].sum()), int(v[max(0, d):n - max(0, -d)].sum())
            k = (k * v + u // 2) // max(u, 1)
        total, now = int(a.sum()), int(b.sum())         # it is in both
        return min(max((k * total + now // 2) // max(now, 1), ONE // 4), 4 * ONE)

    def new_frame(s, camera, image):
        if s.camera is None:
            s.camera = camera
            camera.uc.hook_add(UC_HOOK_CODE, lambda *_: s._scale(), begin=session.SEARCH_START, end=session.SEARCH_START)
        super().new_frame(camera, image)
        if s.key is None:
            s.key, s.before = (s.last, ONE, (0, 0)), s.last
            return
        picture, level, at = s.key
        at = at[0] + s.moved[0], at[1] + s.moved[1]
        far = any(abs(d) > most for d, most in zip(at, KEY))
        if far:                                         # so errors add up only when the camera turns, not while it is held
            picture, level, at = s.before, s.level, s.moved
        s.level = min(max((level * s.ratio(picture, s.last, at) + ONE // 2) // ONE, ONE // 16), 16 * ONE)
        s.key = (s.last, s.level, (0, 0)) if far else (picture, level, at)
        s.before = s.last

    def started(s, camera, chosen):
        s.first, s.last_match, s.on = s.level, s.level, False

    def _scale(s):
        if not s.on:
            return
        c, words = s.camera, lambda at: np.frombuffer(bytes(s.camera.uc.mem_read(chase.WORK + at, LENGTH)), '<i4')
        for at, since in ((FIRST, s.first), (LAST, s.last_match)):
            k = s.level * ONE // since
            if abs(k - ONE) < SMALL:
                continue
            s._put(chase.WORK + at, scaled(words(at), k).tobytes(), at == LAST)
            put = lambda a, v, renewed=False: s._put(a, struct.pack('<i', v), renewed)
            if at == LAST:
                put(MEAN, max(256 - ((256 - c.read(MEAN, 'i')) * k // ONE), 0), True)
                continue
            for a in (BLUE, RED):
                put(a, min(max(128 + ((c.read(a, 'i') - 128) * k + ONE // 2) // ONE, 0), 255))
            put(COLOUR, min(c.read(COLOUR, 'i') * k // ONE * k // ONE, 65535))
            wider = max(k, k * k // ONE)                # brighter: the factor fits the subject less well the larger it is
            for a in (*LIMITS, *(c.params + o for o in MORE_LIMITS)):
                v = c.read(a, 'i')
                if v not in NO_LIMIT and v:
                    put(a, v * wider // ONE)
                    s.plain[v * wider // ONE] = v

    def _put(s, at, data, renewed=False):
        """Write until the end of this search. renewed: the original writes it anew when it finds the subject."""
        s.kept[at] = bytes(s.camera.uc.mem_read(at, len(data))), renewed
        s.camera.uc.mem_write(at, data)

    def search(s, camera, deliver):
        s.kept, s.plain = {}, {}
        super().search(camera, deliver)
        found = camera.read(chase.LOST_COUNT, 'i') == 0
        for at, (old, renewed) in s.kept.items():
            if not (found and renewed):
                camera.uc.mem_write(at, old)
        for a in LIMITS:                                # the original may have copied a scaled limit into the one in use
            v = camera.read(a, 'i')
            if v in s.plain:
                camera.write(a, 'i', s.plain[v])
        if found:
            s.last_match = s.level
        else:
            s.on = not s.on

class Always(Matched):
    """The references follow in every frame, not only after a refusal."""
    on = property(lambda s: True, lambda s, v: None)

class Rows(Matched):
    """Only the better comparison of the rows, to see what each part does."""
    def _scale(s):
        pass

VERSIONS = {'rows': Rows, 'always': Always, 'matched': Matched}
