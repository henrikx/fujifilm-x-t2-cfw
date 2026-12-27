"""The one square that UltraTrack draws: smooth without trailing behind in a swing. Integers, 1/16 pixel of 640.

The square is not a filter over the tracker's places, which would lag. It is carried by what is known well: the movement of the whole
picture, or in front of an empty sky the subject's own usual movement. Only what is left over, the noise of the place and slow
movements, is smoothed: hardly followed when small, at once when large.

What is drawn is seen some 0.13 s after its picture was taken, so in a swing it is drawn ahead, by the way of LEAD ms. More
than that shoots past where a swing stops. The focus knows nothing of this: it uses the tracker's place.
"""
import dataclasses

SUB = 16
CALM = 3 * SUB              # what is left over up to here is mostly noise ...
SLOW = 6                    # ... and a share of 1/6 of it is taken per frame of 16 ms
FAR = 24 * SUB              # farther off it was found again elsewhere: the square goes there at once
LEAD = 70                   # ms ahead
CALM_SPEED = 160            # 1/256 pixel in 16 ms, 40 pixels a second: up to here nothing is added, from twice that all of it
MOST_AHEAD = 40 * 256       # 1/256 pixel: enough for a hand's swing; in a jerk 80 shot farther past the stop and gained nothing
SMALLEST, USUAL, LARGEST = 24, 30, 360     # pixels, its side; usual: the camera's own box, 33 of the screen's 720

@dataclasses.dataclass
class Shown:
    x: float                # pixels
    y: float
    side: int
    seen: bool              # else drawn as waiting
    ahead_x: float          # where it is drawn
    ahead_y: float

def size(spot=0, grain=0):
    """The side for a subject of this half size, 1.4 times as wide as it. spot, grain: samples of 2 pixels; 0: not known by that."""
    half = 2 * (spot or grain)
    return max(half * 14 // 5, SMALLEST) if half else USUAL

class Square:
    def __init__(s, side=USUAL):
        s.start = s.wide = 16 * min(max(side, SMALLEST), LARGEST)       # 1/16 pixel: at the press and now
        s.x = s.y = None                                # 1/256 pixel
        s.vx = s.vy = 0                                 # of the subject against the scene, 1/4096 pixel per ms
        s.ux = s.uy = 0                                 # its movement in the picture over the last 30 ms, 1/256 pixel in 16 ms
        s.time, s.waited = 0, 0

    @property
    def side(s):
        return s.wide >> 5 << 1                         # the camera is told halves of it

    def step(s, time, x, y, seen, dx, dy, size=4096):
        """x, y: the tracker's place, dx, dy: how far the scene has moved in the picture since the last frame; 1/16 pixel."""
        # as large as the subject has become, but not for less than a sixteenth: noise does not move it, and it does not pump
        want = min(max(s.start * size >> 12, 16 * SMALLEST), 16 * LARGEST)
        s.wide = min(max(s.wide, want - (want >> 4)), want + (want >> 4))
        x, y, dx, dy, dt = 16 * x, 16 * y, 16 * dx, 16 * dy, min(max(time - s.time, 1), 100)
        s.time = time
        if s.x is None:
            s.x, s.y = x, y
        else:
            px, py = s.x + dx + s.vx * dt // 16, s.y + dy + s.vy * dt // 16
            ex, ey = x - px, y - py
            far = max(abs(ex), abs(ey))
            if far > 16 * FAR:
                s.x, s.y, s.vx, s.vy, s.ux, s.uy = x, y, 0, 0, 0, 0
            else:
                fx, fy = s.x, s.y
                # the share grows from 1/SLOW to 1 between CALM and three times that
                k = min(max((far - 16 * CALM) * 256 // (32 * CALM), 0) + 256 * dt // (16 * SLOW), 256)
                s.x, s.y = px + ex * k // 256, py + ey * k // 256
                s.vx += ex * 16 // dt * k // 256 // 16
                s.vy += ey * 16 // dt * k // 256 // 16
                if not seen:
                    s.vx, s.vy = s.vx * 7 // 8, s.vy * 7 // 8
                k = 256 * dt // (dt + 30)
                s.ux += ((s.x - fx) * 16 // dt - s.ux) * k // 256
                s.uy += ((s.y - fy) * 16 // dt - s.uy) * k // 256
        share = min(max(max(abs(s.ux), abs(s.uy)) - CALM_SPEED, 0) * 256 // CALM_SPEED, 256)
        ax, ay = (min(max(u * LEAD // 16, -MOST_AHEAD), MOST_AHEAD) * share // 256 for u in (s.ux, s.uy))
        return Shown(s.x / 256, s.y / 256, s.side, seen, (s.x + ax) / 256, (s.y + ay) / 256)
