"""Prototypes that keep the choice of the focus point on the subject. Each is asked just before 0x18b14d4 runs and
returns the window points it may choose (None: all). They use only what the firmware has there: the points' distances
and validity, the follower's point, and the earlier choices."""
import numpy as np
import point_choice as pc

DEPTH = pc.DEPTH
HOLD = 700                                      # ms without a trusted measurement before everything is allowed again

class Hold:
    """(a) While the follower's own point has no valid measurement, only the last chosen place relative to the
    follower may be used; if that has none either, there is no measurement and focus and boxes stay."""
    def __init__(s, timeout=None):
        s.timeout, s.offset, s.since = timeout, (0, 0), None

    def __call__(s, choice, time, center, points, follower):
        last = choice.last
        if last and last.valid:
            before, _, _, f = choice.last_args
            s.offset, s.since = (last.point[0] - f[0], last.point[1] - f[1]), before
        if s.since is None:
            s.since = time
        if points[follower][0] < 2 or (s.timeout and time - s.since > s.timeout):
            return None
        return {(follower[0] + s.offset[0], follower[1] + s.offset[1])}

class Distance:
    """(b) Only points whose distance is near the subject's last trusted distance, moved on with its speed.
    Trusted: used by the tracker and not held as an outlier. Without one for HOLD ms, everything is allowed."""
    def __init__(s, gate=8, follower_first=False):
        s.gate, s.follower_first, s.seen = gate, follower_first, []

    def expected(s, time):
        t, x = np.array(s.seen[-6:], float).T
        if len(t) < 4:
            return x[-1]
        slope, at = np.polyfit(t - t[-1], x, 1)
        return at + slope * (time - t[-1])

    def __call__(s, choice, time, center, points, follower):
        last = choice.last
        if last and last.valid and last.state in (0, 3):
            before = choice.last_args[0]
            if last.state == 3 or (s.seen and before - s.seen[-1][0] > HOLD):
                s.seen = []
            s.seen.append((before, last.distance))
        if not s.seen or time - s.seen[-1][0] > HOLD:
            return None
        if s.follower_first and points[follower][0] < 2:
            return None
        x = s.expected(time)
        return {p for p, (q, pos) in points.items() if q < 2 and abs(pos - x) <= s.gate * DEPTH}

class FollowerCompetes:
    """Only for finding the cause: the follower's point stays a candidate without a valid measurement. It then wins
    (200 + 85), and the record has no measurement."""
    def __call__(s, choice, time, center, points, follower):
        if points[follower][0] >= 2:
            k = choice.window_points(center).index(follower)
            choice.e.write(pc.FLAGS + 4 * k, 'I', 0x4002)

# existing bytes only
FOLLOWER_WEIGHT = {0x506d: 255, 0x506c: 255}
CENTRE_WEIGHT = {0x5069: 40}                    # nearness to the window's centre, factory 1
DISTANCE_WEIGHT = {0x5060 + i: v for i, v in enumerate((255, 210, 150, 130, 100, 80))}

PREVENTIONS = {None: lambda: None, 'follower competes': FollowerCompetes, 'hold': Hold, 'hold 700 ms': lambda: Hold(700), 'distance': Distance,
               'distance 4': lambda: Distance(4), 'distance 16': lambda: Distance(16),
               'distance unless follower valid': lambda: Distance(follower_first=True)}

def make(name):
    return PREVENTIONS[name]()
