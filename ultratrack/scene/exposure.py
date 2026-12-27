"""The live view's exposure in the tests: it follows the brightness of what the camera sees, late and at a limited speed.

Works on linear light: a scene is developed as tone(light * 2 ** ev), so shadows and lights change by different amounts and what is
too bright turns white. meter() -> follow() -> develop(). light() puts a part of the scene in another light, so that a turn goes from
shade to sun or back; the subject keeps its own light.

  meter     mean over ZONES of the stops of each zone's mean, as a multi-zone meter; only the visible picture. ASSUMED
  follow    a new aim every EVERY ms from the picture of DELAY ms ago, then an even movement towards it, one step per frame. The
            rhythm was measured in the firmware's own code in the emulator: the first change 73-92 ms after the
            scene's, a list of 4 steps for 4 frames of 18 ms.
  SPEEDS    stops per second. ASSUMED: a range
  tone      sRGB with a mild S curve. ASSUMED: like Fujifilm's standard look, not measured
"""
import numpy as np

ZONES = 12, 16
DELAY, EVERY = 80., 73.     # ms
MOST = 2.                   # stops, either way from the start
REST = .1                   # stops: a smaller change is not followed
SPEEDS = {'slow': 1.5, 'middle': 4., 'fast': 8.}
SHADE = 8., 14.             # degrees from the subject's centre: where the other light begins and where it is complete

def tone(x):
    """Linear light -> picture value, 0..1."""
    x = np.clip(x, 0, 1)
    y = np.where(x <= .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055)
    return np.where(x >= 1, 1., y + (y - .5) * y * (1 - y))

def develop(x, ev):
    return tone(x * 2. ** ev)

def meter(picture):
    """Stops of a linear picture (rows x columns x RGB) without its bands."""
    y = picture @ np.array([.2126, .7152, .0722], picture.dtype)
    h, w = (n // z * z for n, z in zip(y.shape, ZONES))
    z = y[:h, :w].reshape(ZONES[0], h // ZONES[0], ZONES[1], w // ZONES[1]).mean((1, 3))
    return float(np.log2(z + 1e-4).mean())

def follow(times, metered, speed, most=MOST):
    """Exposure of each frame in stops, 0 on the first. times: ms; metered: meter() of each frame's light."""
    times, metered = np.asarray(times, float), np.asarray(metered, float)
    aim, ev, due, out = 0., 0., times[0] + EVERY, [0.]
    for before, now in zip(times, times[1:]):
        if now >= due:
            due += EVERY * np.ceil((now - due + 1e-6) / EVERY)
            seen = max(np.searchsorted(times, now - DELAY, 'right') - 1, 0)
            new = float(np.clip(metered[0] - metered[seen], -most, most))
            if abs(new - ev) >= REST:
                aim = new
        reach = speed * (now - before) / 1000
        ev += float(np.clip(aim - ev, -reach, reach))
        out.append(ev)
    return np.array(out)

def light(angle, stops):
    """Factor on the light of the scene `angle` degrees to the right of the subject."""
    x = np.clip((np.asarray(angle, float) - SHADE[0]) / (SHADE[1] - SHADE[0]), 0, 1)
    return 2. ** (stops * x * x * (3 - 2 * x))
