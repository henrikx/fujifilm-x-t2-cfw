"""Prototypes of two follower changes for ultratrack/sim/session.py's Camera. They work around the original search, in Python;
no ARM patch exists.

A prototype has new_frame(camera, image), called for every live frame before the follower gets it, and
search(camera, deliver), called instead of the search of a following frame; deliver() runs the original one.
started(camera, chosen) follows every start; chosen: at a point sent by the AF task, not after a loss.
"""
import numpy as np
import chase

MEMORY = ((0x1c75000, 0x2000), (0x1aaf000, 0x1000), (0x1d1d000, 0x4000), (chase.WORK, 0x24d820))   # follower's state

class Movement:
    """Search from where the movement of the whole picture puts the subject. The movement is measured on row and
    column sums of the 160x120 image. While the subject is lost it adds up from the last match."""
    LIMIT = 60, 30                      # largest movement looked for, 160x120 pixels
    ROWS = slice(7, 113)                # the bands above and below the picture do not move

    def __init__(s):
        s.last, s.total = None, np.zeros(2)

    def shrink(s, image):
        return chase.scale_image(chase.to_ycc(image), 160)[s.ROWS, :, 0].astype(np.float32)

    def estimate(s, a, b):
        """Movement of the picture content from a to b, in 640x480 pixels."""
        return tuple(4 * s._shift(a.mean(axis), b.mean(axis), limit) for axis, limit in zip((0, 1), s.LIMIT))

    @staticmethod
    def _shift(a, b, limit):
        n, best = len(a), (np.inf, 0)
        for d in sorted(range(-limit, limit + 1), key=abs):
            u, v = a[max(0, -d):n - max(0, d)], b[max(0, d):n - max(0, -d)]
            e = np.abs((u - u.mean()) - (v - v.mean())).mean()
            if e < best[0]:
                best = e, d
        return best[1]

    def new_frame(s, camera, image):
        small = s.shrink(image)
        if s.last is not None:
            if not camera.following or camera.read(chase.LOST_COUNT, 'i') == 0:
                s.total = np.zeros(2)
            s.total = s.total + s.estimate(s.last, small)
        s.last = small

    def started(s, camera, chosen):
        pass

    def search(s, camera, deliver):
        size, shift = camera.working_size, []
        for axis in (0, 1):
            at = camera.read(chase.RECTS + 32 + 4 * axis, 'i')      # left, top of the last match, working pixels
            d = int(s.total[axis] * size[0] / chase.W)
            shift.append(min(max(d, 2 - at), size[axis] - 20 - at))
        camera.shift = shift
        deliver()
        camera.shift = None

class TemplateCheck:
    """Compare every match with the subject as it looked at the first start. A match that differs too much is taken
    back and the frame counts as lost, through the original code's own path for a frame without a match."""
    LIMIT = 0.55        # mean difference / (contrast of the first look + 4). A fixed limit of 17-26 luma levels
                        # fits one subject only: this one grows with the subject's contrast

    def __init__(s, limit=LIMIT):
        s.limit, s.first, s.image, s.rejected = limit, None, None, 0

    def new_frame(s, camera, image):
        s.image = chase.scale_image(chase.to_ycc(image), 320)[..., 0].astype(np.float32)

    @staticmethod
    def patch(image, x, y):
        x, y = int(round(x / 2 - 8)), int(round(y / 2 - 8))
        return image[y:y + 16, x:x + 16] if 0 <= x <= 304 and 0 <= y <= 224 else None

    def difference(s, x, y):
        """Smallest relative difference from the first look within 4 image pixels of (x, y)."""
        out = [np.inf]
        for dx in range(-4, 5, 2):
            for dy in range(-4, 5, 2):
                p = s.patch(s.image, x + dx, y + dy)
                if p is not None:
                    out.append(np.abs((p - p.mean()) - (s.first - s.first.mean())).mean())
        return min(out) / (s.first.std() + 4)

    def started(s, camera, chosen):
        """A start. The look is kept through restarts after a loss, and renewed when the user's point is used."""
        if s.first is None or chosen:
            s.first = s.patch(s.image, *camera.starts[-1][1])

    def search(s, camera, deliver):
        before = [(a, bytes(camera.uc.mem_read(a, n))) for a, n in MEMORY]
        s.deliver(camera, deliver)
        r = camera._result()
        if r.lost or s.first is None or s.difference(r.x, r.y) <= s.limit:
            return
        s.rejected += 1
        camera.queue.clear()                        # drop the result message of the match that is taken back
        for a, data in before:
            camera.uc.mem_write(a, data)
        for k in range(5):                          # nothing in this frame can match
            camera.uc.mem_write(chase.IMAGES + chase.IMAGE_LEN * k, b'\0\0\0\xff' * (chase.IMAGE_LEN // 4))
        deliver()

    def deliver(s, camera, deliver):
        deliver()

class Both(TemplateCheck):
    """Movement as the search start, then the template check."""
    def __init__(s, limit=TemplateCheck.LIMIT):
        super().__init__(limit)
        s.movement = Movement()

    def new_frame(s, camera, image):
        super().new_frame(camera, image)
        s.movement.new_frame(camera, image)

    def deliver(s, camera, deliver):
        s.movement.search(camera, deliver)

PROTOTYPES = {'stock': lambda: None, 'movement': Movement, 'check': TemplateCheck, 'both': Both}
