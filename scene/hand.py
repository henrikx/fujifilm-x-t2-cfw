"""How a hand-held camera moves: it never rests, turns unevenly, misses the aim a little and corrects it.

The size of the tremor was measured on a hand-held camera before a scene at rest, at 60 live-view frames per second. The noise of the measurement is far below it up to about 20 Hz. Rms in degrees (yaw, pitch, roll):

  turning at     3-7 Hz              7-13 Hz             13-21 Hz
  0-4 deg/s      .060 .032 .067      .032 .013 .039      .020 .009 .022
  4-12           .149 .119 .109      .063 .040 .063      .040 .028 .048
  12-25          .316 .149 .201      .081 .042 .125      .048 .038 .078
  over 25        .382 .094 .179      .157 .102 .057      .136 .105 .087   (3 pieces only)

The table holds medians, so it is the even part. On top come jolts, as strong as in the calmest 3.3 s of the measurement (kurtosis
of the movement above some 4 Hz 7-12, strongest quarter second 4-7 times the median, steps of up to 7 px between frames).
Most of that turned out to be re-aiming: the 1.9 s in between are calmer (kurtosis 4, 1.6 times, 3 px; an even
shake: 2.7, 1.5, 2 px). So with jolts this is about twice as rough as the holding still in it: a hard test on purpose, not a
measurement. even() is close to the calm part. Not covered: aim that shifts and stays there while holding.

Assumed, not measured: the sway below 3 Hz (the measurement cannot separate it from intended movement), no further growth
above GROWN deg/s, and the shape of the turn: how lopsided it is, how far it misses (up to 10 %, as in studies of fast
aimed movements) and the time until the correction. Stabilised lenses (OIS) take away part of it; use a lower strength for them.

The camera's position (sway, and the arc it follows around the body in recompose.pose) is assumed too: the measurement cannot
tell it from rotation, so part of the measured rotation may really have been movement.

Only the standard library: this also runs inside Blender. Angles in degrees, times in seconds, the turn starts at 0.
"""
import math, random

#        Hz from, to; rms while holding still: yaw, pitch, roll
BANDS = ((.4, 3, (.20, .10, .10)), (3, 7, (.060, .032, .067)), (7, 13, (.032, .013, .039)), (13, 21, (.020, .009, .022)))
WAVES = 7                   # sines per band and axis
GROWTH = (4.0, 4.0, 2.0)    # yaw, pitch, roll: the tremor is 1 + this times larger ...
GROWN = 25.0                # ... from this turning speed, deg/s
#      Hz from, to; rms in metres, the same along x, y and z
SWAY = ((.4, 3, .002), (3, 7, .0005), (7, 13, .00015))
JOLTS = 2.2                 # per second
JOLT = (.60, .45, .48)      # typical size in degrees (yaw, pitch, roll), spread log-normally by a factor of 2
PUSH = .0015                # typical size in metres
VERSION = 2                 # part of the cache names: bump when the movement changes
SETTLE = 0.65               # s after the turn within which the correction ends

class Hand:
    """One hand-held turn by `angle` degrees with this peak speed (deg/s). strength 0: no tremor and an even turn."""
    def __init__(s, seed, angle=0.0, speed=1.0, strength=1.0):
        r = random.Random(f'hand {seed}')
        s.seed, s.strength, s.angle, s.jolts = seed, strength, abs(angle), {}
        s.waves = [[[(2 * math.pi * r.uniform(lo + (hi - lo) * k / WAVES, lo + (hi - lo) * (k + 1) / WAVES), r.uniform(0, 2 * math.pi),
                      rms[axis] * math.sqrt(2 / WAVES)) for k in range(WAVES)] for lo, hi, rms in BANDS] for axis in range(3)]
        q = random.Random(f'sway {seed}')
        s.swaying = [[(2 * math.pi * q.uniform(lo, hi), q.uniform(0, 2 * math.pi), rms * math.sqrt(2 / WAVES)) for lo, hi, rms in SWAY
                      for _ in range(WAVES)] for _ in range(3)]
        miss = r.choice((-1, 1, 1)) * r.uniform(.02, .10)           # too far more often than short
        even = min(strength, 1)
        s.skew, s.miss = 1 + even * (r.uniform(.8, 1.25) - 1), even * miss
        s.wait, s.correction = r.uniform(.08, .2), r.uniform(.2, .4)
        steps = [s._turn(k / 2000) for k in range(2001)]
        s.duration = max(b - a for a, b in zip(steps, steps[1:])) * 2000 * s.angle / speed

    def _turn(s, x):
        x = min(max(x, 0.0), 1.0)
        return (1 + s.miss) * (1 - math.cos(math.pi * x ** s.skew)) / 2

    def progress(s, t):
        """The intended movement: 0 before the turn, 1 after the correction."""
        if not s.duration:
            return 0.0
        back = min(max((t - s.duration - s.wait) / s.correction, 0.0), 1.0)
        return s._turn(t / s.duration) - s.miss * (1 - math.cos(math.pi * back)) / 2

    def _jolts(s, second):
        """[(start, seconds to the peak, (yaw, pitch, roll) and (x, y, z) at the peak)] of the jolts that start in this second."""
        if second not in s.jolts:
            r = random.Random(f'jolt {s.seed} {second}')
            out, t = [], r.expovariate(JOLTS)
            while t < 1:
                size = r.lognormvariate(0, math.log(2))
                out.append((second + t, r.uniform(.05, .13), [size * a * r.gauss(0, 1) for a in JOLT], [size * PUSH * r.gauss(0, 1) for _ in range(3)]))
                t += r.expovariate(JOLTS)
            s.jolts[second] = out
        return s.jolts[second]

    def jolt(s, t):
        """((yaw, pitch, roll), (x, y, z)) of the jolts at time t: a sudden push, then back with a small swing past."""
        now, turn, push = math.floor(t), [0.0] * 3, [0.0] * 3
        for second in (now - 2, now - 1, now):
            for start, rise, angles, metres in s._jolts(second):
                x = (t - start) / rise
                if 0 < x < 10:
                    k = s.strength * x * math.exp(1 - x) * (1 - .25 * (x - 1))
                    turn, push = [a + k * b for a, b in zip(turn, angles)], [a + k * b for a, b in zip(push, metres)]
        return turn, push

    def tremor(s, t):
        """(yaw, pitch, roll) of everything but the turn itself: the even tremor and the jolts."""
        return tuple(a + b for a, b in zip(s.even(t), s.jolt(t)[0]))

    def even(s, t):
        """(yaw, pitch, roll) of the tremor without jolts."""
        v = abs(s.progress(t + .02) - s.progress(t - .02)) / .04 * s.angle
        grow = min(v / GROWN, 1)
        grow *= grow * (3 - 2 * grow)
        return tuple(s.strength * (1 + g * grow) * sum(a * math.sin(w * t + ph) for band in axis for w, ph, a in band)
                     for axis, g in zip(s.waves, GROWTH))

    def sway(s, t):
        """(x, y, z) of the camera's small movements in metres."""
        return tuple(s.strength * sum(a * math.sin(w * t + ph) for w, ph, a in axis) + b for axis, b in zip(s.swaying, s.jolt(t)[1]))

    def at(s, t):
        """(yaw, pitch, roll) with the turn in yaw."""
        yaw, pitch, roll = s.tremor(t)
        return yaw + s.angle * s.progress(t), pitch, roll
