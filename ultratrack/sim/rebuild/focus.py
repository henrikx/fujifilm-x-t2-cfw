"""Distance of the subject and where the lens goes, for UltraTrack. Integers only.

Readings are (quality, position) per focus point as in ultratrack/sim/point_choice.py: quality 0 or 1 valid, 2 none; larger is nearer; DEPTH is one
depth of field. A focus area is 45 pixels wide, so beside the subject's edge it gives the background's distance or one in between.
So only the point the subject is on counts (`own`), and only while the tracker sees the subject. Those around it are asked when it says
nothing or something else, and only for a distance that fits. Without a reading the distance goes on by its trend, for a while.
A distance that does not fit is believed when it lasts: soon if it is nearer, for what lies between the camera and the subject would hide
it; late if it is farther, for that is what the edge of the subject gives. Each reading of it counts for the time since the last frame, each
one of something else against it, and a missing one for neither, so one that jumps does not start the wait anew.
"""
import dataclasses, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from point_choice import point_xy
from tracker import DEPTH

SUB = 16                    # estimate: 1/16 position unit
REACH = 24                  # pixels, half the way to the next point
GATE = 3 * DEPTH * SUB      # a reading fits if it is this near the expected distance
WIDEN = 6 * DEPTH * SUB     # and more after a while without one: per second, up to twice the gate
NEARER, FARTHER = 60, 400  # ms a distance that does not fit has to last before it is believed
GAP = 120                   # ms, or PERIODS frames if that is longer: it does not last if there is nothing of it for longer
PERIODS = 3
COUNT = 3                   # and so many readings of it are needed
GOES_ON = 400               # ms the trend is followed without a reading
AHEAD = 40                  # ms from the exposure of a reading to its use, ASSUMED
FAST = 10 * DEPTH * SUB      # per second: slower is noise
FASTEST = 80 * DEPTH * SUB  # per second
MOVE = DEPTH * SUB          # the lens stays while the error is smaller

@dataclasses.dataclass
class Output:
    distance: int           # estimate
    lens: int               # where the lens is sent
    valid: bool             # a reading was used
    point: tuple            # the focus point whose reading was used, or the subject's

@dataclasses.dataclass
class Track:
    """A distance and its trend. x: 1/16 unit; v: per 1024 ms."""
    x: int
    time: int
    v: int = 0
    since: int = 0
    count: int = 1
    held: int = 0               # ms, how much speaks for it: only for one that is not believed yet

    def at(s, time):
        t = min(time - s.time, GOES_ON)                 # fading out
        return s.x + s.v * (t - t * t // (2 * GOES_ON)) // 1024

    def off(s, time, z):
        """How far z is from what lies between the last distance and where the trend leads: it may have stopped."""
        a, b = sorted((s.x, s.at(time)))
        return max(a - z, z - b, 0)

    def add(s, time, z):
        """A reading z that belongs to it."""
        dt = max(time - s.time, 1)
        x = s.at(time)
        e = z - x
        s.x, s.time, s.count = x + (e // 2 if abs(e) > 3 * DEPTH * SUB // 2 else e // 4), time, s.count + 1          # small errors are mostly noise
        v = min(max(e * 1024 // max(dt, 33), -FASTEST), FASTEST)
        s.v += v if s.count == 2 and s.since else v // 6

class Focus:
    def __init__(s):
        s.main = s.other = None                 # the subject's distance; one that does not fit it
        s.lens, s.start, s.last, s.dt = 0, None, None, 33

    def step(s, time, points, at, seen=True, place=None):
        """points: {point: (quality, position)}; at: the point the subject is on, place: its pixel. None before the first reading."""
        s.start = time if s.start is None else s.start
        s.dt, s.last = min(max(time - s.last, 1), 200) if s.last is not None else 33, time
        if seen and place:                          # beside the outermost points nothing measures the subject
            x, y = point_xy(at)
            seen = max(abs(place[0] - x), abs(place[1] - y)) <= REACH
        read = lambda p: points[p][1] * SUB if p in points and points[p][0] < 2 else None
        used, own = None, read(at)
        if seen:
            around = [(at[0] + i, at[1] + j) for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j]
            if s.main is None:
                beside = [(read(p), p) for p in around if read(p) is not None and abs(p[0] - at[0]) + abs(p[1] - at[1]) == 1]
                if own is not None:
                    used = at, own
                elif time - s.start >= 100 and beside:                   # nothing on the subject itself: the nearest beside it
                    used = max(beside)[::-1]
                if used:
                    s.main = Track(used[1], time)
                    s.lens = used[1] // SUB
            else:
                want = s.main.at(time)
                gate = min(GATE + WIDEN * (time - s.main.time) // 1024, 2 * GATE)
                close = [p for p in around if abs(p[0] - at[0]) + abs(p[1] - at[1]) == 1 and read(p) is not None and 0 < read(p) - want <= 2 * GATE]
                if s.main.v > FAST and close and (own is None or own < want):       # it comes nearer: what lags behind is mixed with the background
                    used = max((read(p), p) for p in close)[::-1]
                elif own is not None and s.main.off(time, own) <= gate:
                    used = at, own
                elif own is None or own < want:
                    near = [(abs(read(p) - want), p) for p in around if read(p) is not None and abs(read(p) - want) <= GATE // 2]
                    if near:
                        used = min(near)[1], read(min(near)[1])
                if used:
                    s.main.add(time, used[1])
                if used and used[0] == at:
                    s.less(s.dt)
                elif own is not None:
                    s.against(time, own, want)
                    if s.main.time == time and s.main.x == own:
                        used = at, own
        if s.main is None:
            return None
        x, v = s.main.at(time), s.main.v if time - s.main.time <= GOES_ON else 0
        ahead = x + (v * AHEAD // 1024 if abs(v) > FAST else 0)
        if abs(ahead - s.lens * SUB) > (MOVE if abs(v) <= FAST else MOVE // 4):
            s.lens = ahead // SUB
        return Output(x // SUB, s.lens, used is not None, used[0] if used else tuple(at))

    def against(s, time, own, want):
        """The subject's own point says something else."""
        o, nearer = s.other, own > want
        if o and time - o.time <= max(GAP, PERIODS * s.dt) and o.off(time, own) <= GATE * (time - o.time + 33) // 66:
            o.add(time, own)
            o.held += s.dt
        elif o and o.x < want and not nearer and s.less(s.dt):                     # one that jumps; but something nearer is looked at at once
            return
        else:
            s.other = o = Track(own, time, since=time)
        if o.count >= COUNT and o.held >= (NEARER if nearer else FARTHER):
            s.main, s.other = Track(own, time, o.v), None

    def less(s, dt):
        """Something speaks against the other distance. Is it still in question?"""
        if s.other:
            s.other.held -= dt
            if s.other.held <= 0:
                s.other = None
        return s.other is not None
